# AnalyticsHub — multi-company analytics platform

A Flask platform where companies register, get a **private workspace**, upload **CSV/Excel** files and receive an **automatic dashboard** (KPIs, trends, rankings, distributions, plain-language insights). Your **Uber India dashboard** is preserved as the **public demo** at `/demo/` (150,000 bookings, 5 analytic pages, filters, rule-based assistant).

## 1. Run it on Windows (2 minutes)
1. Install Python 3.10+ from python.org (tick **“Add python.exe to PATH”**).
2. Extract this ZIP to a **new** folder (your old project stays untouched).
3. Double-click **`run_windows.bat`**. First run installs dependencies (needs internet), then opens http://127.0.0.1:5000.
4. Stop with `Ctrl+C`.

Mac/Linux: `./run_mac_linux.sh`. Streamlit edition: see section 3A. Tests: `python -m unittest discover -s tests -v`.

## 2. How to use
| URL | What |
|---|---|
| `/` | Landing page |
| `/demo/` | Public Uber India demo (no login) |
| `/register`, `/login` | Create company workspace / sign in (first user = admin) |
| `/workspace` | Your datasets + upload |
| `/datasets/<id>` | Auto dashboard — choose measure, sum/average, grouping, date field |
| `/datasets/<id>/data` | Paged data preview, detected column types, delete |
| `/health` | Health check (for hosting platforms) |

Upload tips: first row = headers; Excel uses the first sheet; dates, currency symbols (₹ $ € £), thousands separators and % are detected automatically; limits default to 25 MB / 500,000 rows (`MAX_UPLOAD_MB`, `MAX_ROWS`).

## 3. Free hosting — which option fits?
| Option | Cost | Accounts + private workspaces | Keeps uploads | Best for |
|---|---|---|---|---|
| **A. Streamlit Community Cloud** (`streamlit_edition/`) | Free | No (no login) | No — files exist only in the visitor's session | Showcasing the demo + instant analysis of a file |
| **B. Google Cloud Run** (full platform) | Free monthly allowance* | Yes | Yes, with a free external PostgreSQL | The complete multi-company product |
| **C. PythonAnywhere free plan** (full platform) | Free | Yes | Yes (persistent disk + SQLite) | Simplest free home for the full app; small and limited |
| D. Docker on your own PC/VPS | Hardware only | Yes | Yes | Full control (`docker compose up -d --build`) |

\*Cloud Run has an always-free monthly allowance (as published by Google: 2 million requests plus a set amount of CPU and memory seconds), but **a billing account with a payment card is required**, and usage beyond the allowance is charged. Set a budget alert. “Google AI Studio” is for building with Gemini and is not a web host; Cloud Run is Google's hosting service. Free tiers change — always confirm current limits on each provider's pricing page.

**Important:** free hosts mostly have *temporary disks*. For the full platform on such hosts, set `STORAGE_BACKEND=db` so uploads are stored inside your PostgreSQL database, and use a free external PostgreSQL (e.g. Neon or Supabase — check their current free limits) via `DATABASE_URL`.

### A. Streamlit Community Cloud (free)
1. Create a **GitHub** repository and upload this whole folder (keep the structure).
2. Go to share.streamlit.io → sign in with GitHub → **Create app**.
3. Repository: yours · Branch: `main` · **Main file path: `streamlit_edition/streamlit_app.py`** → Deploy.
4. Dependencies come from `streamlit_edition/requirements.txt` (next to the main file). If the build can't find them, copy that file to the repository root as `requirements.txt`.

Know the limits: free apps use a public GitHub repo, **sleep after about 12 hours without visitors** (they wake on the next visit), have limited memory (~1–2.7 GB, shared), run in the US, and have **no login or per-company privacy** — anyone with the link can use it, and uploads are never stored. Test locally: `pip install -r streamlit_edition/requirements.txt` then `streamlit run streamlit_edition/streamlit_app.py`.

### B. Google Cloud Run (full platform)
1. Create a free PostgreSQL database (Neon/Supabase) and copy its connection string.
2. Install the Google Cloud CLI, then `gcloud auth login` and `gcloud config set project YOUR_PROJECT` (billing must be enabled).
3. In this folder, generate a key (`python -c "import secrets; print(secrets.token_hex(32))"`) and run:
```
gcloud run deploy analyticshub --source . --region europe-west1 --allow-unauthenticated --max-instances 1 ^
  --memory 1Gi --set-env-vars "APP_ENV=production,STORAGE_BACKEND=db,SECRET_KEY=YOUR_KEY,DATABASE_URL=YOUR_POSTGRES_URL"
```
(on Mac/Linux replace `^` with `\`). Cloud Run prints your HTTPS URL; custom domains can be mapped later. For tighter security, store `SECRET_KEY`/`DATABASE_URL` in Secret Manager instead. `--max-instances 1` keeps the in-memory login throttle consistent. The first visit after idle time is slower (cold start).

### C. PythonAnywhere (free account)
1. Upload the ZIP in *Files*, open a Bash console and `unzip` it. 2. `python3 -m venv ~/hub-venv && source ~/hub-venv/bin/activate && pip install -r ~/AnalyticsHub/requirements.txt` (free disk space is small — if pandas does not fit, use option B). 3. *Web → Add a new web app → Manual configuration* (matching Python version), set the virtualenv path, and edit the WSGI file to: `import sys; sys.path.insert(0, "/home/YOURNAME/AnalyticsHub"); from wsgi import app as application`. 4. Add environment variables in the WSGI file (`os.environ["SECRET_KEY"]=...`, `APP_ENV=production`) and reload. Free accounts have CPU limits and need periodic renewal.

### Production checklist (full platform)
- [ ] `APP_ENV=production`, unique `SECRET_KEY` (the app refuses to start otherwise), HTTPS on
- [ ] PostgreSQL + persistent uploads (`STORAGE_BACKEND=db`, or a persistent `DATA_DIR`) with backups
- [ ] One worker/instance (login throttle and cache are in memory); use Redis + shared storage to scale out
- [ ] Privacy policy/terms before collecting other companies' data

## 3b. AI assistant with Google Gemini (optional, free key)
1. Open **aistudio.google.com**, sign in, click **Get API key** (no card needed for the free tier).
2. Set it as an environment variable — never in the code or the browser:
   - Windows/local: put `GEMINI_API_KEY=your-key` in the `.env` file, then restart.
   - Google Cloud Run: add `GEMINI_API_KEY=...` to `--set-env-vars` (or use Secret Manager).
   - Streamlit Cloud: App → Settings → **Secrets** → `GEMINI_API_KEY = "your-key"`.
3. Optional: `GEMINI_MODEL` (default `gemini-3.5-flash`). Google renames models regularly; if you see “model not found”, set a current name from the AI Studio model list.

Where it appears: **/demo/ai-assistant** (public demo) and **AI Assistant** in every dataset's sidebar (private workspaces). Without a key the demo falls back to the rule-based assistant.

How it protects your data: only an **aggregated summary** (column names, totals, top categories, chart values) is sent — never raw rows; the key stays on the server; workspace users must tick a consent box each time; questions are rate-limited per user/IP; answers are told to use the summary only. **Free-tier caveats:** Google's free tier is rate-limited (quotas differ by model and change without notice, and can be zero for some models) and, per Google, free-tier data may be used to improve its products — so avoid confidential datasets, or enable billing on the key for paid-tier data terms.

## 4. Security built in
Hashed passwords · CSRF protection on every form · login throttling · open-redirect protection · secure/HttpOnly/SameSite cookies · security headers · **tenant isolation** (every dataset lookup is scoped to the signed-in user's company; cross-company access returns 404 — covered by automated tests) · uploads are re-encoded to a private compressed file under a random name, never served directly.

## 5. Project layout
```
analyticshub/  app.py (routes, auth, uploads) · analytics.py (type detection + auto dashboards) · ai.py (Gemini)
               demo.py (Uber demo) · models.py · config.py · templates/ · static/ · data/uber.csv.gz
streamlit_edition/ (free Streamlit app) · wsgi.py · serve.py (Windows) · tests/ · Dockerfile · docker-compose.yml · Procfile
```

## 6. Honest limitations & next steps
- The demo's KPIs are recomputed from the workbook and may differ from your original Power BI measures (DAX definitions weren't in the ZIP). Currency is shown as ₹ — confirm units before external publication.
- The AI assistant uses Gemini only when you set a `GEMINI_API_KEY`; otherwise the demo uses simple rules. AI answers can be wrong — verify important figures on the dashboard.
- Not yet included: inviting teammates (the `role` field is ready), password reset by email, billing, Excel multi-sheet selection, per-dataset sharing. These are the natural next stages.
