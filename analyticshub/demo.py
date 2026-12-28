"""Public Uber India demo dashboard (bundled sample workbook)."""
import functools
from pathlib import Path

import pandas as pd
from flask import Blueprint, render_template, request

from . import ai

bp = Blueprint("demo", __name__, url_prefix="/demo")
DATA = Path(__file__).parent / "data" / "uber.csv.gz"
PAGES = {
    "overview": ("Executive overview", "A consolidated view of operating performance."),
    "vehicle": ("Vehicle analytics", "Demand and performance by vehicle category."),
    "revenue": ("Revenue analytics", "Revenue trends and payment mix."),
    "rider": ("Rider analytics", "Booking outcomes and cancellation patterns."),
    "location": ("Location analytics", "Pickup demand and booking activity by hour."),
}
NAV = [("home", "Home", "demo.home", "⌂"), ("overview", "Overview", "demo.page", "◫"), ("vehicle", "Vehicle", "demo.page", "◇"),
       ("revenue", "Revenue", "demo.page", "₹"), ("rider", "Rider", "demo.page", "♙"), ("location", "Location", "demo.page", "⌖"),
       ("ai", "AI Assistant", "demo.ai_page", "✦")]


@functools.lru_cache(maxsize=1)
def frame():
    d = pd.read_csv(DATA, parse_dates=["Date"], low_memory=False)
    d["Hour"] = pd.to_numeric(d["Time"].astype(str).str[:2], errors="coerce")
    d["Month"] = d["Date"].dt.to_period("M").astype(str)
    d["Done"] = d["Booking Status"].eq("Completed")
    return d


def _n(v, dg=0):
    return "—" if pd.isna(v) else f"{v:,.{dg}f}"


def filtered():
    d, m = frame(), None
    v = request.args.get("vehicle", "All")
    mask = pd.Series(True, index=d.index)
    if v != "All":
        mask &= d["Vehicle Type"].eq(v)
    for key, op in (("start", pd.Series.ge), ("end", pd.Series.le)):
        ts = pd.to_datetime(request.args.get(key, ""), errors="coerce")
        if pd.notna(ts):
            mask &= op(d["Date"], ts)
    return d[mask]


def metrics(d):
    t, c = len(d), d[d.Done]
    canc = d["Booking Status"].str.contains("cancel", case=False, na=False).sum()
    pct = lambda a: f"{a / t:.1%}" if t else "—"
    return [
        {"label": "Total bookings", "value": _n(t), "note": "All booking records"},
        {"label": "Completed rides", "value": _n(len(c)), "note": f"{pct(len(c))} completion rate"},
        {"label": "Booking revenue", "value": "₹" + _n(c["Booking Value"].sum()), "note": "Completed rides only"},
        {"label": "Ride distance", "value": _n(c["Ride Distance"].sum(), 1) + " km", "note": "Completed rides only"},
        {"label": "Cancellation rate", "value": pct(canc), "note": f"{_n(canc)} cancelled bookings"},
        {"label": "Avg booking value", "value": "₹" + _n(c["Booking Value"].mean(), 1), "note": "Per completed ride"},
        {"label": "Avg ride distance", "value": _n(c["Ride Distance"].mean(), 1) + " km", "note": "Per completed ride"},
        {"label": "Avg customer rating", "value": _n(c["Customer Rating"].mean(), 2), "note": f"Driver {_n(c['Driver Ratings'].mean(), 2)}"},
    ]


def _chart(cid, title, kind, s, prefix="", dg=0):
    return {"id": cid, "title": title, "type": kind, "prefix": prefix,
            "labels": [str(x) for x in s.index], "values": [round(float(x), dg) if dg else int(round(float(x))) for x in s.values]}


def charts(d, page):
    c, out = d[d.Done], []
    has = lambda *p: page in p
    if has("overview", "revenue"):
        out.append(_chart("trend", "Revenue over time", "line", c.groupby("Month")["Booking Value"].sum(), "₹"))
    if has("overview", "vehicle"):
        out.append(_chart("vehicles", "Bookings by vehicle", "bar", d["Vehicle Type"].value_counts().head(8)))
    if has("overview", "revenue"):
        out.append(_chart("payments", "Revenue by payment method", "doughnut", c.groupby("Payment Method")["Booking Value"].sum().sort_values(ascending=False), "₹"))
    if has("overview", "rider"):
        out.append(_chart("status", "Booking status mix", "bar", d["Booking Status"].value_counts()))
    if has("overview", "location"):
        out.append(_chart("locations", "Top pickup locations", "hbar", d["Pickup Location"].value_counts().head(10)))
    if has("rider"):
        out.append(_chart("cr", "Customer cancellation reasons", "hbar", d["Reason for cancelling by Customer"].value_counts().head(8)))
        out.append(_chart("dr", "Driver cancellation reasons", "hbar", d["Driver Cancellation Reason"].value_counts().head(8)))
    if has("vehicle"):
        out.append(_chart("dist", "Average ride distance by vehicle (km)", "bar", c.groupby("Vehicle Type")["Ride Distance"].mean().sort_values(ascending=False), "", 1))
        out.append(_chart("vrev", "Revenue by vehicle", "bar", c.groupby("Vehicle Type")["Booking Value"].sum().sort_values(ascending=False), "₹"))
    if has("location"):
        out.append(_chart("hours", "Bookings by hour of day", "line", d.groupby("Hour").size().rename(lambda h: f"{int(h):02d}:00")))
        out.append(_chart("drops", "Top drop locations", "hbar", d["Drop Location"].value_counts().head(10)))
    return out


def _ctx(d):
    f = frame()
    return {"vehicle_options": sorted(f["Vehicle Type"].dropna().unique()), "active_vehicle": request.args.get("vehicle", "All"),
            "start_date": request.args.get("start", ""), "end_date": request.args.get("end", ""),
            "min_date": f["Date"].min().date().isoformat(), "max_date": f["Date"].max().date().isoformat(),
            "row_count": len(d), "nav": [(k, l, ep, i) for k, l, ep, i in NAV], "mode": "demo",
            "filter_partial": "_filters_demo.html"}


def _render(page, title, sub):
    d = filtered()
    return render_template("dashboard.html", page=page, title=title, subtitle=sub, metrics=metrics(d),
                           charts=charts(d, page) if page != "home" else [], insights=[], **_ctx(d))


@bp.get("/")
def home():
    return _render("home", "Uber India", "AI-enabled operations intelligence")


@bp.get("/<any(overview,vehicle,revenue,rider,location):page>")
def page(page):
    return _render(page, *PAGES[page])


def rule_answer(q, d):
    m = {x["label"]: x for x in metrics(d)}
    c = d[d.Done]
    if "cancel" in q:
        top = d["Reason for cancelling by Customer"].value_counts()
        return f"Cancellation rate is {m['Cancellation rate']['value']} ({m['Cancellation rate']['note']}). Top customer reason: {top.index[0] if len(top) else '—'}."
    if "vehicle" in q or "auto" in q or "bike" in q:
        s = d["Vehicle Type"].value_counts()
        return f"{s.index[0]} is the most booked vehicle with {s.iloc[0]:,} bookings ({s.iloc[0] / len(d):.1%})." if len(s) else "No data for this filter."
    if "pay" in q or "upi" in q or "cash" in q:
        s = c["Payment Method"].value_counts()
        return f"{s.index[0]} is the most used payment method ({s.iloc[0] / len(c):.1%} of completed rides)." if len(s) else "No data for this filter."
    if "location" in q or "pickup" in q:
        s = d["Pickup Location"].value_counts()
        return f"Busiest pickup point: {s.index[0]} with {s.iloc[0]:,} bookings." if len(s) else "No data for this filter."
    return (f"{len(d):,} bookings, {m['Completed rides']['value']} completed, revenue {m['Booking revenue']['value']}, "
            f"average booking value {m['Avg booking value']['value']}, cancellation rate {m['Cancellation rate']['value']}.")


@bp.route("/ai-assistant", methods=["GET", "POST"])
def ai_page():
    d, answer, engine = filtered(), None, "gemini" if ai.enabled() else "rules"
    if request.method == "POST":
        q = request.form.get("question", "").strip()
        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
        if not q:
            answer = "Please enter a question about the dashboard data."
        elif engine == "gemini" and not ai.allow("demo:" + ip):
            answer = "You've asked several questions in a short time — please wait a few minutes and try again."
        elif engine == "gemini":
            try:
                answer = ai.ask(q, ai.demo_context(d))
            except ai.AIError as e:
                engine, answer = "rules", f"{e}\n\nRule-based answer instead: " + rule_answer(q.lower(), d)
        else:
            answer = "Based on the currently filtered data: " + rule_answer(q.lower(), d)
    return render_template("ai.html", page="ai", title="AI assistant", subtitle="Ask questions about the demo data.", answer=answer,
                           engine=engine, ai_on=ai.enabled(), **_ctx(d))
