"""Catalogue + access-control tests."""
import io, re, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analyticshub.app import create_app  # noqa: E402
from analyticshub.models import db, Product, Grant, User, Company  # noqa: E402


def token(html):
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ""


class ProductsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.tmp.name}/t.db",
                               "DATA_DIR": Path(self.tmp.name) / "d", "STORAGE_BACKEND": "file"})
        self.c = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove(); db.engine.dispose()
        self.tmp.cleanup()

    def _register(self, email="client@acme.com", company="Acme"):
        t = token(self.c.get("/register").text)
        return self.c.post("/register", data={"csrf_token": t, "company_name": company, "name": "T",
                                              "email": email, "password": "correct-horse-battery"},
                           follow_redirects=True)

    def test_seed_and_public_catalogue(self):
        with self.app.app_context():
            prods = db.session.scalars(db.select(Product)).all()
            self.assertGreaterEqual(len(prods), 12)
        r = self.c.get("/products")
        self.assertEqual(r.status_code, 200)
        self.assertIn("organized by service", r.text)
        self.assertIn("More on the way", r.text)  # service sections render even when nothing is public

    def test_hidden_until_public(self):
        r = self.c.get("/products")
        with self.app.app_context():
            p = db.session.scalar(db.select(Product).filter_by(slug="delivery-risk-dashboard"))
            self.assertFalse(p.is_public)
            self.assertNotIn("Delivery Risk Dashboard", r.text)  # not public by default
            p.is_public = True; p.deploy_url = "https://d.example.streamlit.app"; db.session.commit()
        r = self.c.get("/products")
        self.assertIn("Delivery Risk Dashboard", r.text)
        self.assertIn("https://d.example.streamlit.app", r.text)

    def test_admin_hidden_for_regular_users(self):
        self._register()
        r = self.c.get("/admin/products")
        self.assertEqual(r.status_code, 404)

    def test_admin_grant_flow(self):
        self._register("client@acme.com", "Acme")
        with self.app.app_context():
            admin = db.session.scalar(db.select(User).filter_by(email="client@acme.com"))
            admin.is_site_admin = True; db.session.commit()
            pid = db.session.scalar(db.select(Product).filter_by(slug="customer-churn-dashboard")).id
            cid = db.session.scalar(db.select(Company)).id
        r = self.c.get("/admin/products")
        self.assertEqual(r.status_code, 200)
        tok = token(r.text)
        r2 = self.c.post("/admin/grants/toggle", data={"csrf_token": tok, "product_id": pid, "company_id": cid},
                         follow_redirects=True)
        self.assertIn("Access granted", r2.text)
        # the client company now sees the app in ITS workspace (tenant isolation check)
        other = self.app.test_client()
        t = token(other.get("/register").text)
        other.post("/register", data={"csrf_token": t, "company_name": "Beta", "name": "B",
                                      "email": "b@beta.com", "password": "correct-horse-battery"},
                   follow_redirects=True)
        mine = self.c.get("/workspace").text
        theirs = other.get("/workspace").text
        self.assertIn("Customer Churn Dashboard", mine)
        self.assertNotIn("Customer Churn Dashboard", theirs)
        # revoke again
        r3 = self.c.post("/admin/grants/toggle", data={"csrf_token": tok, "product_id": pid, "company_id": cid},
                         follow_redirects=True)
        self.assertIn("Access revoked", r3.text)
        self.assertNotIn("Customer Churn Dashboard", self.c.get("/workspace").text)

    def test_site_admin_bootstrap_by_email(self):
        import os
        os.environ["SITE_ADMIN_EMAIL"] = "boss@statwise.com"
        app2 = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.tmp.name}/t2.db",
                           "DATA_DIR": Path(self.tmp.name) / "d2", "STORAGE_BACKEND": "file"})
        c2 = app2.test_client()
        t = token(c2.get("/register").text)
        c2.post("/register", data={"csrf_token": t, "company_name": "StatWise", "name": "D",
                                   "email": "boss@statwise.com", "password": "correct-horse-battery"},
                follow_redirects=True)
        with app2.app_context():
            u = db.session.scalar(db.select(User).filter_by(email="boss@statwise.com"))
            self.assertTrue(u.is_site_admin)
        self.assertEqual(c2.get("/admin/products").status_code, 200)
        os.environ.pop("SITE_ADMIN_EMAIL")


if __name__ == "__main__":
    unittest.main()
