import functools
import io
import os
import re
import time
import uuid
from urllib.parse import urlparse

import pandas as pd
from flask import (Flask, abort, flash, jsonify, redirect, render_template, request, url_for)
from flask_login import (LoginManager, current_user, login_required, login_user, logout_user)
from flask_wtf.csrf import CSRFProtect

from . import ai, analytics, catalog, demo
from .config import Config
from .models import Company, Dataset, DatasetFile, Grant, Product, User, db

login_manager = LoginManager()
csrf = CSRFProtect()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_attempts = {}  # (ip) -> [timestamps]; simple brute-force throttle (use Redis for multi-worker)


def _throttled(key, limit=8, window=300):
    now = time.time()
    hits = [t for t in _attempts.get(key, []) if now - t < window]
    _attempts[key] = hits
    return len(hits) >= limit


def _safe_next(target):
    if not target:
        return None
    u = urlparse(target)
    return target if not u.netloc and not u.scheme and target.startswith("/") and not target.startswith("//") else None


@functools.lru_cache(maxsize=8)
def _load(did, stamp, dt_cols, path):
    """path == "" means the bytes live in the database (STORAGE_BACKEND=db)."""
    src = path or io.BytesIO(db.session.get(DatasetFile, did).content)
    return pd.read_csv(src, compression="gzip", parse_dates=list(dt_cols), low_memory=False)


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    if app.config["IS_PROD"] and app.config["SECRET_KEY"] == "dev-only-change-me":
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production.")
    from .config import BASE
    (BASE / "instance").mkdir(exist_ok=True)
    app.config["DATA_DIR"].mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Please sign in to continue."
    app.register_blueprint(demo.bp)

    @login_manager.user_loader
    def load_user(uid):
        return db.session.get(User, int(uid))

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("X-Frame-Options", "DENY")
        r.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config["IS_PROD"]:
            r.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.endpoint and request.endpoint != "static" and current_user.is_authenticated:
            r.headers["Cache-Control"] = "no-store"
        return r

    # ------------------------------------------------------------ public
    @app.get("/")
    def home():
        return render_template("home.html")

    @app.get("/health")
    def health():
        try:
            db.session.execute(db.text("SELECT 1"))
            return jsonify(status="ok")
        except Exception:
            return jsonify(status="db_error"), 500

    # ------------------------------------------------------------ auth
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("workspace"))
        if request.method == "POST":
            f = request.form
            company, name = f.get("company_name", "").strip(), f.get("name", "").strip()
            email, pw = f.get("email", "").strip().lower(), f.get("password", "")
            err = None
            if not (company and name):
                err = "Company name and your name are required."
            elif not EMAIL_RE.match(email) or len(email) > 255:
                err = "Please enter a valid email address."
            elif len(pw) < 10:
                err = "Password must be at least 10 characters."
            elif db.session.scalar(db.select(User).filter_by(email=email)):
                err = "An account with this email already exists. Please sign in."
            if err:
                flash(err, "error")
                return render_template("auth.html", mode="register", form=f), 400
            co = Company(name=company[:150])
            site_admin_email = (os.getenv("SITE_ADMIN_EMAIL") or app.config.get("SITE_ADMIN_EMAIL", "")).strip().lower()
            u = User(company=co, name=name[:120], email=email, role="admin",
                     is_site_admin=bool(site_admin_email) and email == site_admin_email)
            u.set_password(pw)
            db.session.add_all([co, u])
            db.session.commit()
            login_user(u)
            flash("Your private workspace is ready. Upload your first dataset.", "success")
            return redirect(url_for("workspace"))
        return render_template("auth.html", mode="register", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("workspace"))
        if request.method == "POST":
            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
            if _throttled(ip):
                flash("Too many attempts. Please wait a few minutes and try again.", "error")
                return render_template("auth.html", mode="login", form={}), 429
            email = request.form.get("email", "").strip().lower()
            u = db.session.scalar(db.select(User).filter_by(email=email))
            if u and u.check_password(request.form.get("password", "")):
                login_user(u, remember=bool(request.form.get("remember")))
                return redirect(_safe_next(request.args.get("next")) or url_for("workspace"))
            _attempts.setdefault(ip, []).append(time.time())
            flash("Incorrect email or password.", "error")
            return render_template("auth.html", mode="login", form={"email": email}), 401
        return render_template("auth.html", mode="login", form={})

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("home"))

    # ------------------------------------------------------------ workspace
    def own_dataset(did):
        """Tenant isolation: a dataset is only reachable through the signed-in user's company."""
        ds = db.session.scalar(db.select(Dataset).filter_by(id=did, company_id=current_user.company_id))
        if ds is None:
            abort(404)
        return ds

    def frame_of(ds):
        dt = tuple(c["name"] for c in ds.schema if c["kind"] == "datetime")
        if ds.storage_path == "db":
            if ds.blob is None:
                abort(410)
            return _load(ds.id, str(ds.created_at), dt, "")
        path = app.config["DATA_DIR"] / ds.storage_path
        if not path.exists():
            abort(410)
        return _load(ds.id, path.stat().st_mtime, dt, str(path))

    @app.get("/workspace")
    @login_required
    def workspace():
        ds = db.session.scalars(db.select(Dataset).filter_by(company_id=current_user.company_id)
                                .order_by(Dataset.created_at.desc())).all()
        apps = db.session.scalars(db.select(Product).join(Grant, Grant.product_id == Product.id)
                                  .filter(Grant.company_id == current_user.company_id)
                                  .order_by(Product.sort_order)).all()
        return render_template("workspace.html", datasets=ds, apps=apps,
                               exts=sorted(app.config["ALLOWED_EXTENSIONS"]),
                               max_mb=app.config["MAX_CONTENT_LENGTH"] // 1048576)

    @app.post("/datasets/upload")
    @login_required
    def upload():
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Please choose a CSV or Excel (.xlsx) file.", "error")
            return redirect(url_for("workspace"))
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in app.config["ALLOWED_EXTENSIONS"]:
            flash("Unsupported file type. Upload a .csv or .xlsx file.", "error")
            return redirect(url_for("workspace"))
        try:
            df, schema = analytics.ingest(f.stream, ext, app.config["MAX_ROWS"])
        except analytics.IngestError as e:
            flash(str(e), "error")
            return redirect(url_for("workspace"))
        buf = io.BytesIO()
        df.to_csv(buf, index=False, compression="gzip")
        use_db = app.config["STORAGE_BACKEND"] == "db"
        rel = "db" if use_db else f"{current_user.company_id}/{uuid.uuid4().hex}.csv.gz"
        if not use_db:
            dest = app.config["DATA_DIR"] / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(buf.getvalue())
        name = (request.form.get("name") or f.filename.rsplit(".", 1)[0]).strip()[:200] or "Untitled dataset"
        ds = Dataset(company_id=current_user.company_id, uploaded_by=current_user.id, name=name,
                     original_filename=f.filename[:255], storage_path=rel, row_count=len(df),
                     col_count=df.shape[1], schema=schema)
        if use_db:
            ds.blob = DatasetFile(content=buf.getvalue())
        db.session.add(ds)
        db.session.commit()
        flash(f"“{name}” uploaded: {len(df):,} rows, {df.shape[1]} columns detected.", "success")
        return redirect(url_for("dataset", did=ds.id))

    @app.get("/datasets/<int:did>")
    @login_required
    def dataset(did):
        ds = own_dataset(did)
        df = frame_of(ds)
        a = request.args
        res = analytics.build_dashboard(df, ds.schema, a.get("metric"), a.get("group"), a.get("date"), a.get("agg", "sum"))
        return render_template("dashboard.html", page="dash", title=ds.name, subtitle=ds.original_filename, ds=ds,
                               metrics=res["kpis"], charts=res["charts"], insights=res["insights"], res=res,
                               row_count=len(df), mode="dataset", filter_partial="_filters_dataset.html", nav=None)

    @app.get("/datasets/<int:did>/data")
    @login_required
    def dataset_data(did):
        ds = own_dataset(did)
        df = frame_of(ds)
        page = max(1, request.args.get("page", 1, type=int))
        per = 50
        chunk = df.iloc[(page - 1) * per: page * per]
        return render_template("data.html", ds=ds, cols=list(df.columns), rows=chunk.astype(object).where(chunk.notna(), "").values.tolist(),
                               page="data", pg=page, pages=max(1, -(-len(df) // per)), mode="dataset", nav=None, title=ds.name,
                               subtitle="Data preview", row_count=len(df))

    @app.route("/datasets/<int:did>/assistant", methods=["GET", "POST"])
    @login_required
    def dataset_assistant(did):
        ds = own_dataset(did)
        answer = err = None
        q = request.form.get("question", "").strip()
        if request.method == "POST" and ai.enabled():
            if not q:
                err = "Please enter a question."
            elif not request.form.get("consent"):
                err = "Please tick the consent box to send the dataset summary to Gemini."
            elif not ai.allow(f"user:{current_user.id}"):
                err = "You've asked several questions in a short time — please wait a few minutes."
            else:
                df = frame_of(ds)
                try:
                    answer = ai.ask(q, analytics.llm_context(df, ds.schema, analytics.build_dashboard(df, ds.schema)))
                except ai.AIError as e:
                    err = str(e)
        return render_template("assistant.html", page="ai", title=ds.name, subtitle="AI assistant", ds=ds, mode="dataset", nav=None,
                               ai_on=ai.enabled(), answer=answer, err=err, q=q)

    @app.post("/datasets/<int:did>/delete")
    @login_required
    def dataset_delete(did):
        ds = own_dataset(did)
        p = None if ds.storage_path == "db" else app.config["DATA_DIR"] / ds.storage_path
        db.session.delete(ds)
        db.session.commit()
        if p:
            p.unlink(missing_ok=True)
        flash("Dataset deleted.", "success")
        return redirect(url_for("workspace"))

    # ------------------------------------------------------------ errors
    for code, msg in ((404, "We couldn't find that page."), (410, "This dataset's file is no longer available."),
                      (413, "That file is too large."), (500, "Something went wrong on our side.")):
        app.register_error_handler(code, lambda e, c=code, m=msg: (render_template("error.html", code=c, message=m), c))

    with app.app_context():
        db.create_all()
        catalog.seed(db)
        _bootstrap_site_admin(app)

    @app.get("/demos")
    def demos():
        slugs = ("clinical-cdisc-ai-agent", "market-ai-assistant")
        prods = {p.slug: p for p in db.session.scalars(
            db.select(Product).filter(Product.slug.in_(slugs)))}
        return render_template("demos.html", page="demos", prods=prods)

    # ------------------------------------------------------------ catalogue (public)
    @app.get("/products")
    def products():
        pubs = db.session.scalars(db.select(Product).filter_by(is_public=True)
                                  .order_by(Product.sort_order)).all()
        granted_ids = set()
        if current_user.is_authenticated:
            granted_ids = {g.product_id for g in db.session.scalars(
                db.select(Grant).filter_by(company_id=current_user.company_id))}
        from .catalog import SERVICES
        return render_template("products.html", page="products", products=pubs,
                               services=SERVICES, granted_ids=granted_ids)

    # ------------------------------------------------------------ admin (site admin)
    def require_site_admin():
        if not (current_user.is_authenticated and current_user.is_site_admin):
            abort(404)

    @app.get("/admin/products")
    @login_required
    def admin_products():
        require_site_admin()
        prods = db.session.scalars(db.select(Product).order_by(Product.sort_order)).all()
        cos = db.session.scalars(db.select(Company).order_by(Company.name)).all()
        grants = {(g.company_id, g.product_id): g for g in db.session.scalars(db.select(Grant))}
        return render_template("admin_products.html", page="admin", products=prods, companies=cos,
                               grants=grants)

    @app.post("/admin/products/<int:pid>/update")
    @login_required
    def admin_product_update(pid):
        require_site_admin()
        p = db.session.get(Product, pid) or abort(404)
        p.deploy_url = request.form.get("deploy_url", "").strip()[:400]
        p.is_public = bool(request.form.get("is_public"))
        p.tagline = request.form.get("tagline", p.tagline).strip()[:250]
        db.session.commit()
        flash(f"Catalogue entry “{p.name}” updated.", "success")
        return redirect(url_for("admin_products"))

    @app.post("/admin/grants/toggle")
    @login_required
    def admin_grant_toggle():
        require_site_admin()
        pid, cid = int(request.form["product_id"]), int(request.form["company_id"])
        g = db.session.scalar(db.select(Grant).filter_by(company_id=cid, product_id=pid))
        if g:
            db.session.delete(g)
            msg = "Access revoked."
        else:
            db.session.add(Grant(company_id=cid, product_id=pid,
                                 note=request.form.get("note", "")[:250]))
            msg = "Access granted — the app now appears in that company's workspace."
        db.session.commit()
        flash(msg, "success")
        return redirect(url_for("admin_products"))

    return app


def _bootstrap_site_admin(app):
    """The e-mail in SITE_ADMIN_EMAIL (or the very first user) becomes the site admin."""
    import os as _os
    email = (_os.getenv("SITE_ADMIN_EMAIL") or app.config.get("SITE_ADMIN_EMAIL", "")).strip().lower()
    if email:
        u = db.session.scalar(db.select(User).filter_by(email=email))
        if u and not u.is_site_admin:
            u.is_site_admin = True
            db.session.commit()
