"""Production-style local server (Windows-friendly). Usage: python serve.py"""
import os
from waitress import serve
from dotenv import load_dotenv

load_dotenv()
from wsgi import app  # noqa: E402

port = int(os.getenv("PORT", "5000"))
print(f"AnalyticsHub running on http://127.0.0.1:{port}  (Ctrl+C to stop)")
serve(app, host=os.getenv("HOST", "127.0.0.1"), port=port, threads=8)
