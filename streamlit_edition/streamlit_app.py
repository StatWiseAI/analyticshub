"""AnalyticsHub — Streamlit edition: Uber India demo + instant dashboard for your own CSV/Excel file.

No accounts, no database: uploaded files live only in your browser session and are never stored.
Run locally:  streamlit run streamlit_edition/streamlit_app.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from analyticshub import ai, analytics  # noqa: E402

try:  # key from Streamlit secrets (cloud) or the GEMINI_API_KEY environment variable (local)
    import os
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
    if "GEMINI_MODEL" in st.secrets:
        os.environ["GEMINI_MODEL"] = st.secrets["GEMINI_MODEL"]
except Exception:  # no secrets file configured
    pass

st.set_page_config(page_title="AnalyticsHub", page_icon="📊", layout="wide")
PALETTE = ["#e51b32", "#17191d", "#8c929a", "#c7cbd0", "#f28a98", "#555d68", "#b5bac1"]


@st.cache_data(show_spinner="Loading demo data…")
def demo_frame():
    d = pd.read_csv(ROOT / "analyticshub" / "data" / "uber.csv.gz", parse_dates=["Date"], low_memory=False)
    d["Hour"] = pd.to_numeric(d["Time"].astype(str).str[:2], errors="coerce")
    d["Month"] = d["Date"].dt.to_period("M").astype(str)
    d["Done"] = d["Booking Status"].eq("Completed")
    return d


@st.cache_data(show_spinner="Reading and analysing your file…", max_entries=3)
def ingest(raw: bytes, ext: str):
    import io
    return analytics.ingest(io.BytesIO(raw), ext, 500_000)


def figure(c):
    layout = dict(margin=dict(l=10, r=10, t=10, b=10), height=300, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                  font=dict(color="#777c83"), showlegend=c["type"] == "doughnut", colorway=PALETTE)
    p = c.get("prefix", "")
    if c["type"] == "doughnut":
        f = go.Figure(go.Pie(labels=c["labels"], values=c["values"], hole=.65, textinfo="none", marker=dict(colors=PALETTE)))
    elif c["type"] == "hbar":
        f = go.Figure(go.Bar(x=c["values"], y=c["labels"], orientation="h", marker_color="#191b1f"))
        layout["yaxis"] = dict(autorange="reversed")
    elif c["type"] == "line":
        f = go.Figure(go.Scatter(x=c["labels"], y=c["values"], mode="lines+markers", fill="tozeroy", line=dict(color="#e51b32", width=3),
                                 fillcolor="rgba(229,27,50,.06)"))
    else:
        f = go.Figure(go.Bar(x=c["labels"], y=c["values"], marker_color="#191b1f"))
    if p and c["type"] != "doughnut":
        f.update_traces(hovertemplate=f"%{{x}} %{{y}}<extra></extra>" if c["type"] != "hbar" else "%{y} %{x}<extra></extra>")
    f.update_layout(**layout)
    return f


def show_charts(charts):
    for i in range(0, len(charts), 2):
        cols = st.columns(2)
        for col, c in zip(cols, charts[i:i + 2]):
            with col, st.container(border=True):
                st.markdown(f"**{c['title']}**")
                st.plotly_chart(figure(c), width="stretch", config={"displayModeBar": False})


def series_chart(cid, title, kind, s, prefix=""):
    return {"id": cid, "title": title, "type": kind, "prefix": prefix, "labels": [str(x) for x in s.index],
            "values": [round(float(v), 2) for v in s.values]}


def assistant_box(key, context_fn, consent_text=None):
    """Ask-Gemini box. Streamlit's shared host means no login: the daily quota is shared by all visitors, so limit per session."""
    st.markdown("#### ✦ Ask the AI assistant")
    if not ai.enabled():
        st.caption("Gemini is not enabled. Add GEMINI_API_KEY to the app's secrets (free key from Google AI Studio) to turn it on.")
        return
    ok = st.checkbox(consent_text, key=key + "c") if consent_text else True
    q = st.text_input("Your question", key=key + "q", max_chars=500, placeholder="e.g. Which segment drives most of the total?")
    if st.button("Ask Gemini", key=key + "b", disabled=not (ok and q.strip())):
        n = st.session_state.get("ai_n", 0)
        if n >= 15:
            st.warning("Question limit for this session reached — refresh the page to start a new session.")
            return
        st.session_state["ai_n"] = n + 1
        with st.spinner("Gemini is analysing…"):
            try:
                st.session_state[key + "a"] = ai.ask(q, context_fn())
            except ai.AIError as e:
                st.session_state[key + "a"] = "⚠️ " + str(e)
    if st.session_state.get(key + "a"):
        st.info(st.session_state[key + "a"])


def demo_tab():
    d = demo_frame()
    with st.sidebar:
        st.subheader("Demo filters")
        veh = st.selectbox("Vehicle type", ["All"] + sorted(d["Vehicle Type"].dropna().unique()))
        lo, hi = d["Date"].min().date(), d["Date"].max().date()
        rng = st.date_input("Date range", (lo, hi), min_value=lo, max_value=hi)
    if veh != "All":
        d = d[d["Vehicle Type"] == veh]
    if isinstance(rng, tuple) and len(rng) == 2:
        d = d[(d["Date"] >= pd.Timestamp(rng[0])) & (d["Date"] <= pd.Timestamp(rng[1]))]
    c, t = d[d.Done], max(len(d), 1)
    canc = d["Booking Status"].str.contains("cancel", case=False, na=False).sum()
    k = st.columns(4)
    k[0].metric("Total bookings", f"{len(d):,}")
    k[1].metric("Completed rides", f"{len(c):,}", f"{len(c) / t:.1%} completion", delta_color="off")
    k[2].metric("Booking revenue", f"₹{c['Booking Value'].sum():,.0f}")
    k[3].metric("Cancellation rate", f"{canc / t:.1%}")
    k = st.columns(4)
    k[0].metric("Avg booking value", f"₹{c['Booking Value'].mean():,.1f}")
    k[1].metric("Avg ride distance", f"{c['Ride Distance'].mean():,.1f} km")
    k[2].metric("Avg customer rating", f"{c['Customer Rating'].mean():.2f}")
    k[3].metric("Avg driver rating", f"{c['Driver Ratings'].mean():.2f}")
    show_charts([
        series_chart("a", "Revenue over time", "line", c.groupby("Month")["Booking Value"].sum(), "₹"),
        series_chart("b", "Bookings by vehicle", "bar", d["Vehicle Type"].value_counts()),
        series_chart("c", "Revenue by payment method", "doughnut", c.groupby("Payment Method")["Booking Value"].sum()),
        series_chart("d", "Booking status mix", "bar", d["Booking Status"].value_counts()),
        series_chart("e", "Top pickup locations", "hbar", d["Pickup Location"].value_counts().head(10)),
        series_chart("f", "Bookings by hour of day", "line", d.groupby("Hour").size().rename(lambda h: f"{int(h):02d}:00")),
    ])
    st.caption("Sample data bundled with the project. Revenue/distance use completed rides only.")
    assistant_box("demo", lambda: ai.demo_context(d))


def upload_tab():
    st.write("Upload a **CSV** or **Excel (.xlsx)** file. It is analysed in your session only and is **not stored**.")
    f = st.file_uploader("Choose a file", type=["csv", "xlsx"])
    if not f:
        return
    try:
        df, schema = ingest(f.getvalue(), f.name.rsplit(".", 1)[-1].lower())
    except analytics.IngestError as e:
        st.error(str(e))
        return
    d = analytics.pick_defaults(schema)
    c = st.columns(4)
    metric = c[0].selectbox("Measure", d["numerics"] or [None], index=d["numerics"].index(d["metric"]) if d["metric"] else 0)
    agg = c[1].selectbox("Aggregate", ["sum", "mean"])
    group = c[2].selectbox("Group by", d["cats"] or [None], index=d["cats"].index(d["group"]) if d["group"] else 0)
    date = c[3].selectbox("Date field", d["dates"] or [None])
    res = analytics.build_dashboard(df, schema, metric, group, date, agg)
    cols = st.columns(min(len(res["kpis"]), 6))
    for col, m in zip(cols, res["kpis"]):
        col.metric(m["label"], m["value"], m["note"], delta_color="off")
    if res["insights"]:
        st.info("**✦ Automatic insights**\n\n" + "\n".join(f"- {i}" for i in res["insights"]))
    show_charts(res["charts"])
    assistant_box("up", lambda: analytics.llm_context(df, schema, res),
                  "I understand that summary statistics of my file (column names, totals, top categories) are sent to Google's Gemini API — not the raw rows. Free-tier data may be used by Google to improve its products.")
    with st.expander("Detected columns and data preview"):
        st.dataframe(pd.DataFrame(schema), width="stretch", hide_index=True)
        st.dataframe(df.head(200), width="stretch")


st.markdown("## Analytics<span style='color:#e51b32'>Hub</span>", unsafe_allow_html=True)
t1, t2 = st.tabs(["Uber India demo", "Analyse your own data"])
with t1:
    demo_tab()
with t2:
    upload_tab()
