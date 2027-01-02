"""Ingestion (read, clean, profile) and automatic dashboards for uploaded datasets."""
import re

import numpy as np
import pandas as pd

METRIC_HINTS = ("revenue", "sales", "amount", "value", "price", "total", "profit", "cost", "income", "qty", "quantity")
_NUM_STRIP = re.compile(r"[,\s₹$€£%]")


class IngestError(ValueError):
    pass


def read_table(file_obj, ext):
    """Dispatch CSV / TSV / Excel (xlsx + legacy xls) into a DataFrame."""
    if ext in ("tsv",):
        return pd.read_csv(file_obj, sep="\t")
    return _read_table(file_obj, ext)


def _read_table(file_obj, ext):
    try:
        if ext in ("xlsx", "xls"):
            df = pd.read_excel(file_obj, sheet_name=0,
                               engine="openpyxl" if ext == "xlsx" else "xlrd")
        else:
            for enc in ("utf-8-sig", "latin-1"):
                file_obj.seek(0)
                try:
                    df = pd.read_csv(file_obj, encoding=enc, sep=None, engine="python")
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise IngestError("Could not decode this CSV file.")
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError(f"The file could not be read ({type(exc).__name__}). Check that it is a valid {ext.upper()} file.")
    return df


def _kind(s: pd.Series, name: str) -> str:
    nn = s.dropna()
    if nn.empty:
        return "empty"
    if pd.api.types.is_bool_dtype(s):
        return "category"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    n, u = len(nn), nn.nunique()
    if pd.api.types.is_numeric_dtype(s):
        if u == n and n > 20 and (pd.api.types.is_integer_dtype(s) or (nn % 1 == 0).all()) and not any(h in name.lower() for h in METRIC_HINTS):
            return "id"
        return "numeric"
    return "id" if (u / n > 0.9 and n > 20) else "category"


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(how="all").dropna(axis=1, how="all").copy()
    cols, seen = [], {}
    for i, c in enumerate(df.columns):
        c = str(c).strip() or f"column_{i + 1}"
        seen[c] = seen.get(c, 0) + 1
        cols.append(c if seen[c] == 1 else f"{c}_{seen[c]}")
    df.columns = cols
    for c in df.columns:
        s = df[c]
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            s = s.astype("string").str.strip().replace("", pd.NA)
            nn = s.dropna()
            if nn.empty:
                df[c] = s
                continue
            num = pd.to_numeric(nn.str.replace(_NUM_STRIP, "", regex=True), errors="coerce")
            if num.notna().mean() >= 0.95:
                df[c] = pd.to_numeric(s.str.replace(_NUM_STRIP, "", regex=True), errors="coerce")
                continue
            sample = nn.sample(min(len(nn), 300), random_state=0)
            dt = pd.to_datetime(sample, errors="coerce", format="mixed")
            if dt.notna().mean() >= 0.9 and not nn.str.fullmatch(r"\d{1,6}").mean() > 0.5:
                df[c] = pd.to_datetime(s, errors="coerce", format="mixed")
                continue
            df[c] = s.astype(object).where(s.notna(), None)
    return df.reset_index(drop=True)


def profile(df: pd.DataFrame) -> list:
    out = []
    for c in df.columns:
        s = df[c]
        out.append({"name": c, "kind": _kind(s, c), "missing": int(s.isna().sum()),
                    "unique": int(s.nunique(dropna=True))})
    return out


def ingest(file_obj, ext, max_rows):
    df = read_table(file_obj, ext)
    if df.empty:
        raise IngestError("The file contains no data rows.")
    if len(df) > max_rows:
        raise IngestError(f"The file has {len(df):,} rows; the limit is {max_rows:,}.")
    df = clean(df)
    if df.shape[1] < 1 or df.empty:
        raise IngestError("No usable columns were found in this file.")
    return df, profile(df)


# ---------------------------------------------------------------- formatting
def human(v, prefix=""):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    a = abs(v)
    for lim, suf in ((1e9, "B"), (1e6, "M"), (1e4, "K")):
        if a >= lim:
            return f"{prefix}{v / lim:,.2f}{suf}"
    return f"{prefix}{v:,.0f}" if a >= 100 or float(v).is_integer() else f"{prefix}{v:,.2f}"


# ---------------------------------------------------------------- dashboard
def pick_defaults(schema):
    by = lambda k: [c["name"] for c in schema if c["kind"] == k]
    nums = by("numeric")
    metric = next((n for h in METRIC_HINTS for n in nums if h in n.lower()), nums[0] if nums else None)
    rows = max((c["unique"] + c["missing"] for c in schema), default=1)
    info = {c["name"]: c for c in schema}
    cats = [c["name"] for c in schema if c["kind"] == "category" and 2 <= c["unique"] <= 40]
    # prefer well-populated, low-cardinality columns as the default grouping
    cats.sort(key=lambda n: (info[n]["missing"] / max(rows, 1) > 0.2, info[n]["unique"]))
    return {"metric": metric, "group": cats[0] if cats else None,
            "date": (by("datetime") or [None])[0], "numerics": nums, "cats": cats, "dates": by("datetime")}


def build_dashboard(df, schema, metric=None, group=None, date=None, agg="sum"):
    d = pick_defaults(schema)
    metric = metric if metric in d["numerics"] else d["metric"]
    group = group if group in d["cats"] else d["group"]
    date = date if date in d["dates"] else d["date"]
    agg = agg if agg in ("sum", "mean") else "sum"
    kpis, charts, insights = [], [], []

    cells = df.shape[0] * df.shape[1]
    kpis += [{"label": "Records", "value": f"{len(df):,}", "note": "Rows in dataset"},
             {"label": "Columns", "value": str(df.shape[1]), "note": f"{len(d['numerics'])} numeric · {len(d['cats'])} categorical"},
             {"label": "Completeness", "value": f"{1 - df.isna().sum().sum() / cells:.1%}", "note": "Non-empty cells"}]
    if metric:
        m = df[metric]
        kpis.append({"label": f"Total {metric}", "value": human(m.sum()), "note": f"Average {human(m.mean())}"})
        kpis += [{"label": f"Median {metric}", "value": human(m.median()), "note": "Typical value"},
                 {"label": f"Max {metric}", "value": human(m.max()), "note": f"Min {human(m.min())}"}]
    label = f"{agg.title() if agg == 'sum' else 'Average'} of {metric}" if metric else "Record count"

    def agg_by(key, n=10):
        if metric:
            s = df.groupby(key, observed=True)[metric].agg(agg)
        else:
            s = df.groupby(key, observed=True).size()
        return s.sort_values(ascending=False).head(n)

    if date:
        t = df.dropna(subset=[date])
        span_days = (t[date].max() - t[date].min()).days if len(t) else 0
        freq = "D" if span_days <= 62 else ("M" if span_days <= 365 * 6 else "Y")
        g = t.groupby(t[date].dt.to_period(freq))
        s = g[metric].agg(agg) if metric else g.size()
        if len(s) > 1:
            charts.append({"id": "trend", "title": f"{label} over time", "type": "line",
                           "labels": [str(x) for x in s.index], "values": [round(float(x), 2) for x in s.fillna(0).values]})
            h = len(s) // 2
            a, b = s.iloc[:h].mean(), s.iloc[h:].mean()
            insights.append(f"Peak period is {s.idxmax()} ({human(s.max())}).")
            if a:
                ch = (b - a) / abs(a)
                insights.append("The second half of the period is roughly flat versus the first half." if abs(ch) < 0.005
                                else f"The second half of the period averages {ch:+.0%} versus the first half.")
    if group:
        s = agg_by(group)
        charts.append({"id": "groups", "title": f"{label} by {group}", "type": "hbar",
                       "labels": s.index.astype(str).tolist(), "values": [round(float(x), 2) for x in s.values]})
        if len(s):
            tot = s.sum()
            insights.append(f"“{s.index[0]}” leads {group} with {human(s.iloc[0])}" + (f" ({s.iloc[0] / tot:.0%} of the top {len(s)})." if tot else "."))
    others = [c for c in d["cats"] if c != group][:2]
    for i, c in enumerate(others):
        s = df[c].value_counts().head(7)
        charts.append({"id": f"share{i}", "title": f"Records by {c}", "type": "doughnut", "count": True,
                       "labels": s.index.astype(str).tolist(), "values": [int(x) for x in s.values]})
    if metric:
        v = df[metric].dropna()
        if len(v) > 1 and v.nunique() > 1:
            h, edges = np.histogram(v, bins=min(20, max(5, int(np.sqrt(len(v))))))
            charts.append({"id": "hist", "title": f"Distribution of {metric}", "type": "bar",
                           "labels": [human(e) for e in edges[:-1]], "values": [int(x) for x in h]})
            q1, q3 = v.quantile([.25, .75])
            out = int(((v < q1 - 1.5 * (q3 - q1)) | (v > q3 + 1.5 * (q3 - q1))).sum())
            if out:
                insights.append(f"{out:,} unusual {metric} values detected outside the typical range.")
    worst = max(schema, key=lambda c: c["missing"])
    if worst["missing"]:
        insights.append(f"“{worst['name']}” has the most gaps: {worst['missing']:,} empty cells ({worst['missing'] / len(df):.0%}).")
    return {"kpis": kpis, "charts": charts, "insights": insights[:5],
            "sel": {"metric": metric, "group": group, "date": date, "agg": agg}, "opts": d}


def llm_context(df, schema, res):
    """Compact aggregate summary of a dataset for the AI assistant (no raw rows)."""
    out = [f"Dataset with {len(df):,} rows and {df.shape[1]} columns."]
    out.append("Columns: " + "; ".join(f"{c['name']} ({c['kind']}, {c['missing']:,} empty)" for c in schema))
    for c in schema:
        n, s = c["name"], df[c["name"]]
        if c["kind"] == "numeric":
            out.append(f"{n}: sum {human(s.sum())}, mean {human(s.mean())}, median {human(s.median())}, min {human(s.min())}, max {human(s.max())}")
        elif c["kind"] == "datetime" and s.notna().any():
            out.append(f"{n}: from {s.min():%Y-%m-%d} to {s.max():%Y-%m-%d}")
        elif c["kind"] == "category":
            out.append(f"{n} top values: " + "; ".join(f"{k}: {v:,}" for k, v in s.value_counts().head(8).items()))
    sel = res["sel"]
    out.append(f"Default dashboard: {sel['agg']} of {sel['metric']} grouped by {sel['group']} over {sel['date']}.")
    for ch in res["charts"]:
        out.append(f"Chart '{ch['title']}': " + "; ".join(f"{l}: {v:,}" for l, v in list(zip(ch['labels'], ch['values']))[:24]))
    out += ["Insights: " + " ".join(res["insights"])]
    return "\n".join(out)[:9000]
