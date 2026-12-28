"""End-to-end smoke tests. Run:  python -m unittest discover -s tests -v"""
import io, os, re, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analyticshub.app import create_app  # noqa: E402
from analyticshub.models import db  # noqa: E402

CSV = "Order Date,Region,Product,Sales,Order ID\n" + "\n".join(
    f"2024-{1 + i % 12:02d}-{1 + i % 27:02d},{'NSEW'[i % 4]},{'ABC'[i % 3]},{100 + i * 7},{1000 + i}" for i in range(120))


def token(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


class AppTest(unittest.TestCase):
    BACKEND = "file"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.tmp.name}/t.db",
                               "DATA_DIR": Path(self.tmp.name) / "d", "STORAGE_BACKEND": self.BACKEND})
        self.c = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove(); db.engine.dispose()
        self.tmp.cleanup()

    def register(self, client, company, email):
        t = token(client.get("/register").text)
        return client.post("/register", data={"csrf_token": t, "company_name": company, "name": "Tester", "email": email,
                                              "password": "correct-horse-battery"}, follow_redirects=True)

    def upload(self, client, data=CSV, name="sales.csv"):
        t = token(client.get("/workspace").text)
        return client.post("/datasets/upload", data={"csrf_token": t, "file": (io.BytesIO(data.encode()), name)},
                           content_type="multipart/form-data", follow_redirects=True)

    def test_public_pages_and_demo(self):
        for p in ["/", "/login", "/register", "/health", "/demo/", "/demo/overview", "/demo/vehicle", "/demo/revenue",
                  "/demo/rider", "/demo/location", "/demo/ai-assistant", "/demo/overview?vehicle=Auto&start=2025-03-01&end=2025-06-30"]:
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)
        self.assertIn("Booking revenue", self.c.get("/demo/overview").text)
        self.assertEqual(self.c.get("/workspace").status_code, 302)

    def test_register_upload_dashboard(self):
        r = self.register(self.c, "Acme", "a@acme.com")
        self.assertIn("Upload a dataset", r.text)
        r = self.upload(self.c)
        self.assertIn("120 rows", r.text)
        self.assertEqual(self.c.get("/datasets/1").status_code, 200)
        self.assertIn("Automatic insights", self.c.get("/datasets/1?metric=Sales&agg=mean&group=Product").text)
        self.assertEqual(self.c.get("/datasets/1/data").status_code, 200)

    def test_tenant_isolation_and_csrf(self):
        self.register(self.c, "Acme", "a@acme.com"); self.upload(self.c)
        other = self.app.test_client(); self.register(other, "Globex", "g@globex.com")
        self.assertEqual(other.get("/datasets/1").status_code, 404)
        self.assertEqual(other.get("/datasets/1/data").status_code, 404)
        t = token(other.get("/workspace").text)
        self.assertEqual(other.post("/datasets/1/delete", data={"csrf_token": t}).status_code, 404)
        self.assertEqual(other.post("/datasets/upload", data={}).status_code, 400)  # CSRF enforced
        self.assertNotIn("sales.csv", other.get("/workspace").text)

    def test_bad_inputs(self):
        self.register(self.c, "Acme", "a@acme.com")
        self.assertIn("Unsupported", self.upload(self.c, "x", "evil.exe").text)
        self.assertIn("no data", self.upload(self.c, "a,b\n", "e.csv").text.lower())
        t = token(self.app.test_client().get("/register").text)
        r = self.app.test_client().post("/register", data={"csrf_token": t})
        self.assertEqual(r.status_code, 400)

    def test_login_logout_and_open_redirect(self):
        self.register(self.c, "Acme", "a@acme.com")
        t = token(self.c.get("/workspace").text)
        self.c.post("/logout", data={"csrf_token": t})
        c2 = self.app.test_client(); t = token(c2.get("/login").text)
        r = c2.post("/login", data={"csrf_token": t, "email": "a@acme.com", "password": "bad"})
        self.assertEqual(r.status_code, 401)
        r = c2.post("/login?next=//evil.com", data={"csrf_token": t, "email": "a@acme.com", "password": "correct-horse-battery"})
        self.assertTrue(r.headers["Location"].endswith("/workspace"))

    def test_gemini_assistant(self):
        from analyticshub import ai
        calls = []
        ai._post = lambda url, body, key, timeout=30: (calls.append((url, body, key)) or
                                                     {"candidates": [{"content": {"parts": [{"text": "Auto leads."}]}}]})
        os.environ.pop("GEMINI_API_KEY", None)
        t = token(self.c.get("/demo/ai-assistant").text)
        r = self.c.post("/demo/ai-assistant", data={"csrf_token": t, "question": "top vehicle?"})
        self.assertIn("RULE-BASED", r.text); self.assertEqual(calls, [])
        os.environ["GEMINI_API_KEY"] = "test-key"
        try:
            r = self.c.post("/demo/ai-assistant", data={"csrf_token": t, "question": "top vehicle?"})
            self.assertIn("Auto leads.", r.text); self.assertEqual(calls[0][2], "test-key")
            self.assertNotIn("test-key", r.text)
            ctx = calls[0][1]["contents"][0]["parts"][0]["text"]
            self.assertIn("By vehicle", ctx); self.assertNotIn("T198", ctx)  # aggregates only: no booking IDs
            # dataset assistant: consent required, tenant isolation, aggregates only
            self.register(self.c, "Acme", "a@acme.com"); self.upload(self.c)
            t = token(self.c.get("/datasets/1/assistant").text)
            r = self.c.post("/datasets/1/assistant", data={"csrf_token": t, "question": "summary?"})
            self.assertIn("consent", r.text.lower()); n = len(calls)
            r = self.c.post("/datasets/1/assistant", data={"csrf_token": t, "question": "summary?", "consent": "1"})
            self.assertIn("Auto leads.", r.text); self.assertIn("Columns:", calls[n][1]["contents"][0]["parts"][0]["text"])
            other = self.app.test_client(); self.register(other, "Globex", "g@globex.com")
            self.assertEqual(other.get("/datasets/1/assistant").status_code, 404)
            # error mapping
            import urllib.error
            def boom(*a, **k): raise urllib.error.HTTPError("u", 429, "x", {}, None)
            ai._post = boom
            r = self.c.post("/datasets/1/assistant", data={"csrf_token": t, "question": "again?", "consent": "1"})
            self.assertIn("quota", r.text)
        finally:
            os.environ.pop("GEMINI_API_KEY", None)


class AppTestDbStorage(AppTest):
    """Same tests with uploads stored inside the database (for free hosts with temporary disks)."""
    BACKEND = "db"


if __name__ == "__main__":
    unittest.main()
