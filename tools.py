"""Analysis tools. All numbers in the app are calculated here with pandas."""
import base64
import io
import re
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

LOWER_IS_BETTER = ("time", "latency", "delay", "power", "energy", "consumption", "error", "fail", "load", "temp", "cost", "current")
HIGHER_IS_BETTER = ("score", "speed", "per_s", "throughput", "accuracy", "battery", "efficiency", "uptime", "clock", "frequency")
BAD_STATUS = r"fault|fail|broken|damag|repair|needs|require|due|calibrat|out of (?:order|service)|defect|not working"
GOOD_STATUS = r"^(?:no |not )(?:fault|repair|calibration|maintenance|due|damage)|^(?:ok|good|working|operational|passed?)$"


class ToolError(Exception):
    """Raised when a tool cannot answer correctly with the given data.
    `options` are choices the user can click to clarify the request."""

    def __init__(self, message, options=None):
        super().__init__(message)
        self.options = options or []


def words(text: str) -> set:
    """Lower-case words with a simple plural rule: 'sensors' -> 'sensor'."""
    out = set()
    for w in re.findall(r"[a-z0-9]+", str(text).lower()):
        out.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def numeric_columns(df):
    skip = {"id", "trial", "reading", "run", "index", "no", "number"}
    return [c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
            and not (words(c.replace("_", " ")) & skip)]


def text_columns(df):
    return [c for c in df.columns
            if not pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c])]


def direction(column: str):
    """+1 higher is better, -1 lower is better, 0 unknown."""
    name = column.lower()
    if any(k in name for k in HIGHER_IS_BETTER):
        return 1
    if any(k in name for k in LOWER_IS_BETTER):
        return -1
    return 0


def _fmt(value):
    if pd.isna(value):
        return "n/a"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _table(df):
    shown = df.copy()
    for col in shown.columns:
        if pd.api.types.is_float_dtype(shown[col]):
            shown[col] = shown[col].map(_fmt)
        elif pd.api.types.is_datetime64_any_dtype(shown[col]):
            midnight = (shown[col].dropna() == shown[col].dropna().dt.normalize()).all()
            shown[col] = shown[col].dt.strftime("%Y-%m-%d" if midnight else "%Y-%m-%d %H:%M")
    return {"columns": list(map(str, shown.columns)), "rows": shown.astype(str).values.tolist()}


def _png(fig):
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=130, facecolor="#ffffff")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


SERIES_COLORS = ["#111111", "#555555", "#8c8c8c", "#bdbdbd"]
CHART_TYPES = {"bar", "line", "scatter", "histogram", "box"}


def _style(ax, grid="y"):
    """Light, neutral chart styling that matches the interface."""
    ax.set_facecolor("#ffffff")
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#d4d4d4")
    ax.tick_params(colors="#555555", labelsize=8)
    ax.xaxis.label.set_color("#555555")
    ax.yaxis.label.set_color("#555555")
    ax.grid(axis=grid, color="#ececec", linewidth=0.6)
    ax.set_axisbelow(True)


def _bar_chart(series, title, xlabel):
    series = series.dropna().head(25)
    fig, ax = plt.subplots(figsize=(8, max(2.6, 0.42 * len(series) + 1)))
    bars = ax.barh([str(i) for i in series.index], series.values, color="#1a1a1a")
    ax.invert_yaxis()
    ax.bar_label(bars, labels=[_fmt(v) for v in series.values], padding=3, fontsize=8, color="#333333")
    ax.margins(x=0.12)
    ax.set_title(title, loc="left", fontsize=10, color="#111111", pad=10)
    ax.set_xlabel(xlabel, fontsize=8)
    _style(ax, "x")
    ax.tick_params(axis="y", labelsize=8, colors="#333333")
    return _png(fig)


def _chart(kind, series, title, xlabel, df=None, xcol=None, ycol=None):
    kind = (kind or "bar").lower()
    if kind not in CHART_TYPES:
        raise ToolError(f"Chart type '{kind}' is not supported. Choose bar, line, scatter, histogram, or box plot.")
    s = series.dropna().head(25)
    if kind == "bar":
        return _bar_chart(s, title, xlabel)
    if kind == "line":
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.plot([str(i) for i in s.index], s.values, color="#1a1a1a", marker="o", linewidth=1.2)
        ax.set_title(title, loc="left", fontsize=10, color="#111111", pad=10)
        ax.set_xlabel(xlabel, fontsize=8); ax.set_ylabel(xlabel, fontsize=8)
        _style(ax, "y"); fig.autofmt_xdate(rotation=20)
        return _png(fig)
    if kind == "scatter":
        if df is None or xcol is None or ycol is None or xcol not in df.columns or ycol not in df.columns:
            raise ToolError("Scatter plot needs two numeric columns. Try a bar chart instead.")
        if not (pd.api.types.is_numeric_dtype(df[xcol]) and pd.api.types.is_numeric_dtype(df[ycol])):
            raise ToolError("Scatter plot needs two numeric columns. Try a bar chart instead.")
        d = df[[xcol, ycol]].dropna()
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.scatter(d[xcol], d[ycol], color="#1a1a1a", s=18)
        ax.set_title(f"{ycol} vs {xcol}", loc="left", fontsize=10, color="#111111", pad=10)
        ax.set_xlabel(xcol, fontsize=8); ax.set_ylabel(ycol, fontsize=8)
        _style(ax, "y")
        return _png(fig)
    if kind == "histogram":
        vals = pd.to_numeric(s, errors="coerce").dropna()
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.hist(vals, bins=min(12, max(3, len(vals))), color="#1a1a1a")
        ax.set_title(title, loc="left", fontsize=10, color="#111111", pad=10)
        ax.set_xlabel(xlabel, fontsize=8); ax.set_ylabel("count", fontsize=8)
        _style(ax, "y")
        return _png(fig)
    if kind == "box":
        vals = pd.to_numeric(s, errors="coerce").dropna()
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.boxplot(vals, vert=True)
        ax.set_title(title, loc="left", fontsize=10, color="#111111", pad=10)
        ax.set_ylabel(xlabel, fontsize=8)
        _style(ax, "y")
        return _png(fig)
    return _bar_chart(s, title, xlabel)


def _median_item(series):
    """Item whose value is closest to the median (deterministic tie-break)."""
    s = series.dropna()
    if s.empty:
        return None
    med = float(s.median())
    return min(s.index, key=lambda i: (abs(float(s.loc[i]) - med), str(i)))


def explain_why(df, group_by, metric, best, worst):
    """Cautious possible reason from other numeric columns in the same dataset."""
    if best is None or worst is None or str(best) == str(worst):
        return None
    others = [c for c in numeric_columns(df) if c not in {group_by, metric}]
    if not others:
        return None
    means = df[df[group_by].astype(str).isin([str(best), str(worst)])].groupby(df[group_by].astype(str))[others].mean()
    best_key = str(best)
    worst_key = str(worst)
    if best_key not in means.index or worst_key not in means.index:
        # try original
        means = df[df[group_by].isin([best, worst])].groupby(group_by)[others].mean()
        if best not in means.index or worst not in means.index:
            return None
        best_key, worst_key = best, worst
    diffs = []
    for col in others:
        b = means.loc[best_key, col]
        w = means.loc[worst_key, col]
        if pd.isna(b) or pd.isna(w) or float(b) == float(w):
            continue
        diffs.append((abs(float(b) - float(w)) / (abs(float(w)) or 1), col, float(b), float(w)))
    if not diffs:
        return None
    _, col, b, w = max(diffs)
    return (f"Possible reason (may be related to, not proof of cause): {col} differs "
            f"({ _fmt(b) } for {best} vs { _fmt(w) } for {worst}) in this dataset.")


def baseline_compare(series, metric, reference=None):
    """Compare each item to a reference item in the same series."""
    s = series.dropna()
    if len(s) < 2:
        return None
    ref = reference if reference in s.index.astype(str) else None
    if ref is None:
        # allow matching by original index object
        for idx in s.index:
            if str(idx) == str(reference):
                ref = idx
                break
    if ref is None:
        ref = _median_item(s)
    if ref is None or ref not in s.index:
        return None
    ref_val = float(s.loc[ref])
    if ref_val == 0:
        return {"reference": str(ref), "metric": metric, "direction": direction(metric),
                "note": "Baseline comparison unavailable because the reference value is zero.",
                "rows": []}
    d = direction(metric)
    rows = []
    for item, val in s.items():
        ratio = float(val) / ref_val
        if item == ref:
            relation = "reference"
        elif d == 0 or ratio == 1:
            relation = "same"
        else:
            better = (ratio > 1 and d > 0) or (ratio < 1 and d < 0)
            relation = "better" if better else "worse"
        rows.append({"item": str(item), "value": _fmt(val), "reference": str(ref),
                     "reference_value": _fmt(ref_val), "times": round(ratio, 3),
                     "relation": relation})
    return {"reference": str(ref), "metric": metric, "direction": d,
            "label_template": "Compared within {dataset} ({source}). Results from one study, not a general rule.",
            "rows": rows}


def _need(df, *columns):
    for col in columns:
        if col not in df.columns:
            raise ToolError(f"Column '{col}' is not in this dataset. Columns: {', '.join(df.columns)}")


def _need_numeric(df, col):
    _need(df, col)
    if col not in numeric_columns(df) and not pd.api.types.is_numeric_dtype(df[col]):
        raise ToolError(f"Column '{col}' is not numeric (it may contain mixed units or text).")


def aggregate(df, group_by, metric, stat="mean", order="desc", top_n=None, baseline=None, chart_type=None):
    """Average / max / min / total of one metric for each item."""
    _need(df, group_by)
    _need_numeric(df, metric)
    if group_by == metric:
        raise ToolError("The grouping column and the measured column must be different.")
    if stat not in {"mean", "max", "min", "sum", "median"}:
        raise ToolError(f"Unknown statistic '{stat}'.")
    valid = df.dropna(subset=[group_by, metric])
    if valid.empty:
        raise ToolError(f"No usable values in '{metric}'.")
    grouped = valid.groupby(group_by)[metric]
    value = grouped.agg(stat).sort_values(ascending=(order == "asc"))
    table = pd.DataFrame({group_by: value.index, f"{stat} {metric}": value.values,
                          "minimum": grouped.min().reindex(value.index).values,
                          "maximum": grouped.max().reindex(value.index).values,
                          "samples": grouped.count().reindex(value.index).values})
    if top_n:
        table, value = table.head(int(top_n)), value.head(int(top_n))
    high, low = value.idxmax(), value.idxmin()
    name = {"mean": "average", "sum": "total", "max": "maximum", "min": "minimum", "median": "median"}[stat]
    text = [f"Calculated the {name} {metric} for {len(value)} {group_by} value(s)."]
    if len(value) > 1:
        text.append(f"Highest: {high} ({_fmt(value[high])}). Lowest: {low} ({_fmt(value[low])}).")
        if value[low] > 0:
            text.append(f"The highest is {value[high] / value[low]:.1f} times the lowest.")
    else:
        text.append(f"{value.index[0]}: {_fmt(value.iloc[0])}.")
    skipped = len(df) - len(valid)
    if skipped:
        text.append(f"{skipped} row(s) with missing values were skipped.")
    advice = []
    if len(value) > 1 and direction(metric):
        best = high if direction(metric) > 0 else low
        advice.append(f"If {'higher' if direction(metric) > 0 else 'lower'} {metric} is preferred, {best} is the best choice on this measure.")
    chart = _chart(chart_type or "bar", value, f"{name.title()} {metric}", metric, df=df, xcol=group_by, ycol=metric)
    result = {"table": _table(table), "chart": chart,
              "explanation": " ".join(text), "recommendations": advice}
    reason = explain_why(df, group_by, metric, high, low)
    if reason:
        result["why"] = reason
    cmp = baseline_compare(value, metric, baseline)
    if cmp:
        result["baseline"] = cmp
    return result


def performance(df, group_by, baseline=None, chart_type=None):
    """Compare every numeric metric for each item and rank where direction is known."""
    _need(df, group_by)
    metrics = [m for m in numeric_columns(df) if m != group_by]
    if not metrics:
        raise ToolError("This dataset has no numeric measurements to analyze.")
    means = df.dropna(subset=[group_by]).groupby(group_by)[metrics].mean()
    ranked = [m for m in metrics if direction(m) and means[m].nunique() > 1 and means[m].notna().all()]
    partial = [m for m in metrics if means[m].isna().any()]
    text = [f"Compared {len(means)} {group_by} value(s) on {len(metrics)} metric(s) using averages."]
    for m in ranked:
        best = means[m].idxmax() if direction(m) > 0 else means[m].idxmin()
        text.append(f"Best {m}: {best} ({_fmt(means[m][best])}, {'higher' if direction(m) > 0 else 'lower'} is better).")
    if partial:
        text.append(f"Not scored because some items have no value: {', '.join(partial)}.")
    advice, table, chart = [], means.copy(), None
    score = None
    if ranked and len(means) > 1:
        # 0 = worst, 100 = best on each metric; the score is the unweighted mean
        scaled = pd.DataFrame({m: (means[m] - means[m].min()) / (means[m].max() - means[m].min()) for m in ranked})
        scaled = scaled.apply(lambda s: s if direction(s.name) > 0 else 1 - s)
        score = (scaled.mean(axis=1) * 100).round(1).sort_values(ascending=False)
        table = means.loc[score.index]
        table["overall score (0-100)"] = score
        chart = _bar_chart(score, "Overall score (equal weights)", "score, 0-100")
        advice.append(f"{score.index[0]} has the highest overall score ({_fmt(score.iloc[0])}/100). "
                      "The score weighs all ranked metrics equally and is relative to this group only; "
                      "choose by individual metrics if one matters more.")
    elif len(means) > 0:
        chart = _chart(chart_type or "bar", means[metrics[0]], f"Average {metrics[0]}", metrics[0], df=df, xcol=group_by, ycol=metrics[0])
    if chart_type and chart_type != "bar" and ranked and len(means) > 1:
        # allow chart type override on the main score/metric
        main = score if score is not None else means[metrics[0]]
        label = "overall score (0-100)" if score is not None else metrics[0]
        chart = _chart(chart_type, main, f"{label}", label)
    result = {"table": _table(table.reset_index()), "chart": chart,
              "explanation": " ".join(text), "recommendations": advice}
    why = None
    if score is not None and len(score) > 1:
        why = explain_why(df, group_by, "overall score (0-100)", score.idxmax(), score.idxmin())
        # overall score isn't a real df column; try using the strongest ranked metric
        if not why and ranked:
            m = ranked[0]
            best = means[m].idxmax() if direction(m) > 0 else means[m].idxmin()
            worst = means[m].idxmin() if direction(m) > 0 else means[m].idxmax()
            why = explain_why(df, group_by, m, best, worst)
    elif len(means) > 1 and metrics:
        m = metrics[0]
        why = explain_why(df, group_by, m, means[m].idxmax(), means[m].idxmin())
    if why:
        result["why"] = why
    if score is not None:
        cmp = baseline_compare(score, "overall score (0-100)", baseline)
        if cmp:
            result["baseline"] = cmp
    elif len(means) > 1:
        cmp = baseline_compare(means[metrics[0]], metrics[0], baseline)
        if cmp:
            result["baseline"] = cmp
    return result


def failure_rate(df, group_by, failures=None, total=None, status=None, top_n=None, chart_type=None):
    """Failure rate per item, from failure/total counts or from a pass/fail column."""
    _need(df, group_by)
    if failures and total:
        _need_numeric(df, failures)
        _need_numeric(df, total)
        valid = df.dropna(subset=[group_by, failures, total])
        sums = valid.groupby(group_by)[[failures, total]].sum()
        if (sums[total] <= 0).any() or (sums[failures] > sums[total]).any() or (sums[failures] < 0).any():
            raise ToolError(f"Counts are inconsistent: check '{failures}' against '{total}'.")
        rate = sums[failures] / sums[total] * 100
        counts = sums
    elif status:
        _need(df, status)
        valid = df.dropna(subset=[group_by, status])
        values = valid[status].astype(str).str.strip().str.lower()
        if pd.api.types.is_numeric_dtype(valid[status]):
            if not set(valid[status].unique()) <= {0, 1}:
                raise ToolError(f"'{status}' must contain only 0/1 to be used as a failure flag.")
            failed = valid[status] == 1
        else:
            failed = values.str.contains(r"fail|fault|error|broken|defect") & ~values.str.contains(r"^(?:no|not)\b")
        counts = pd.DataFrame({"failed": failed.astype(int), "records": 1}).groupby(valid[group_by]).sum()
        rate = counts["failed"] / counts["records"] * 100
    else:
        raise ToolError("I need either failure and total-tested columns, or a status column, to compute a failure rate.")
    if rate.empty:
        raise ToolError("No usable rows for a failure rate.")
    rate = rate.sort_values(ascending=False)
    table = counts.loc[rate.index].assign(**{"failure rate %": rate}).reset_index()
    worst = rate[rate == rate.max()].index
    text = (f"Failure rate = failures / total x 100. Highest: {', '.join(map(str, worst))} at {_fmt(rate.max())}%. "
            f"Lowest: {rate.idxmin()} at {_fmt(rate.min())}%.")
    advice = [f"Inspect {', '.join(map(str, worst))} first (wiring, supply voltage, handling, batch)."] if rate.max() > 0 else []
    if top_n:
        table, rate = table.head(int(top_n)), rate.head(int(top_n))
    return {"table": _table(table), "chart": _chart(chart_type or "bar", rate, "Failure rate (%)", "%"),
            "explanation": text, "recommendations": advice}


def trend(df, metric, time=None, group_by=None, chart_type=None):
    """Line graph of a metric over time (or over row order)."""
    _need_numeric(df, metric)
    data = df.copy()
    if time:
        _need(data, time)
    else:
        time = "record number"
        data[time] = range(1, len(data) + 1)
    data = data.dropna(subset=[metric, time]).sort_values(time)
    if data.empty:
        raise ToolError(f"No usable values in '{metric}'.")
    groups = list(data.groupby(group_by)) if group_by else [(metric, data)]
    fig, ax = plt.subplots(figsize=(9, 4))
    rows = []
    for i, (name, part) in enumerate(groups[:8]):
        line = part.groupby(time)[metric].mean()
        ax.plot(line.index, line.values, label=str(name), linewidth=1.5,
                color=SERIES_COLORS[i % len(SERIES_COLORS)], linestyle="-" if i < 4 else "--")
        s = part[metric]
        rows.append([str(name), s.mean(), s.min(), s.max(), s.max() - s.min(), s.std()])
    ax.set_title(f"{metric} over {time}", loc="left", fontsize=10, color="#111111", pad=12)
    ax.set_ylabel(metric, fontsize=8)
    ax.set_xlabel(time, fontsize=8)
    _style(ax, "y")
    if group_by:
        ax.legend(frameon=False, fontsize=8, labelcolor="#333333")
    fig.autofmt_xdate()
    table = pd.DataFrame(rows, columns=[group_by or "series", "mean", "min", "max", "range", "std dev"])
    text = " ".join(f"{r[0]}: {_fmt(r[2])} to {_fmt(r[3])}, average {_fmt(r[1])}." for r in rows)
    if len(groups) > 8:
        text += f" Only the first 8 of {len(groups)} series are shown."
    return {"table": _table(table), "chart": _png(fig), "explanation": text, "recommendations": []}


def anomalies(df, metric, time=None, group_by=None, threshold=3.5):
    """Flag unusual readings with the modified z-score (median and MAD), per group."""
    _need_numeric(df, metric)
    data = df.dropna(subset=[metric]).copy()
    if data.empty:
        raise ToolError(f"No usable values in '{metric}'.")
    for col in (time, group_by):
        if col:
            _need(data, col)
    if not time:
        time = "record number"
        data[time] = range(1, len(data) + 1)
    keys = data[group_by] if group_by else pd.Series(metric, index=data.index)
    median = data.groupby(keys)[metric].transform("median")
    deviation = (data[metric] - median).abs()
    mad = deviation.groupby(keys).transform("median")
    data["unusualness"] = (0.6745 * (data[metric] - median) / mad.where(mad > 0)).round(2)
    found = data[data["unusualness"].abs() > float(threshold)]
    names = list(dict.fromkeys(keys))[:6]
    fig, axes = plt.subplots(len(names), 1, figsize=(9, 2.8 * len(names)), squeeze=False)
    for ax, name in zip(axes[:, 0], names):
        part = data[keys == name].sort_values(time)
        ax.plot(part[time], part[metric], linewidth=0.9, color="#1a1a1a")
        flagged = found[keys.loc[found.index] == name]
        ax.scatter(flagged[time], flagged[metric], s=12, color="#c0392b", zorder=3, label="unusual")
        ax.set_title(f"{name}: {len(flagged)} unusual of {len(part)}", loc="left", fontsize=10,
                     color="#111111", pad=10)
        ax.set_ylabel(metric, fontsize=8)
        _style(ax, "y")
        ax.tick_params(axis="x", labelsize=8)
    columns = [c for c in (group_by, time, metric, "unusualness") if c]
    worst = found.reindex(found["unusualness"].abs().sort_values(ascending=False).index)[columns].head(50)
    text = (f"Checked {len(data)} reading(s) of {metric}; {len(found)} are unusual "
            f"(modified z-score beyond {threshold}, based on each series' median).")
    if len(found) > 50:
        text += " The table shows the 50 most extreme."
    if (mad == 0).any():
        text += " Series with almost constant values could not be scored."
    advice = ["Check the flagged times for faults, shutdowns or sensor errors. Unusual does not always mean faulty."] if len(found) else []
    return {"table": _table(worst), "chart": _png(fig), "explanation": text, "recommendations": advice}


def compare_datasets(df_a, df_b, key, columns=None, name_a="A", name_b="B"):
    """Compare two datasets by a key column. Values come only from loaded data."""
    _need(df_a, key); _need(df_b, key)
    if columns:
        for c in columns:
            _need(df_a, c); _need(df_b, c)
            _need_numeric(df_a, c); _need_numeric(df_b, c)
    else:
        columns = [c for c in numeric_columns(df_a) if c in numeric_columns(df_b) and c != key]
    if not columns:
        raise ToolError("No shared numeric columns to compare.")
    rows = []
    notes = []
    for col in columns[:5]:
        a = df_a.groupby(key)[col].agg(["mean","std","count"])
        b = df_b.groupby(key)[col].agg(["mean","std","count"])
        keys = sorted(set(a.index.astype(str)) | set(b.index.astype(str)), key=str)
        for k in keys:
            in_a = k in a.index.astype(str)
            in_b = k in b.index.astype(str)
            va = float(a.loc[a.index.astype(str)==k, "mean"].iloc[0]) if in_a else None
            vb = float(b.loc[b.index.astype(str)==k, "mean"].iloc[0]) if in_b else None
            sa = float(a.loc[a.index.astype(str)==k, "std"].iloc[0]) if in_a else None
            sb = float(b.loc[b.index.astype(str)==k, "std"].iloc[0]) if in_b else None
            ca = int(a.loc[a.index.astype(str)==k, "count"].iloc[0]) if in_a else 0
            cb = int(b.loc[b.index.astype(str)==k, "count"].iloc[0]) if in_b else 0
            diff = (vb - va) if (va is not None and vb is not None) else None
            pct = ((vb - va) / va * 100) if (va not in (None, 0) and vb is not None) else None
            status = "both" if in_a and in_b else ("only A" if in_a else "only B")
            rows.append([k, col,
                         _fmt(va) if va is not None else "n/a",
                         _fmt(vb) if vb is not None else "n/a",
                         _fmt(diff) if diff is not None else "n/a",
                         _fmt(pct) if pct is not None else "n/a",
                         _fmt(sa) if sa == sa and sa is not None else "n/a",
                         _fmt(sb) if sb == sb and sb is not None else "n/a",
                         str(ca), str(cb), status])
            if in_a and in_b and (ca == 1 or cb == 1):
                pass
    repeated = any(int(r[8]) > 1 or int(r[9]) > 1 for r in rows)
    text = f"Compared {name_a} vs {name_b} on {len(columns[:5])} column(s) matched by '{key}'."
    if not repeated:
        text += " With one value per item, a difference may be noise; repeated measurements would be needed for a stronger conclusion."
    else:
        text += " Where repeated measurements exist, mean and standard deviation are shown."
    only = [r[0] for r in rows if r[10] != "both"]
    advice = []
    if only:
        advice.append(f"Present in only one file: {', '.join(sorted(set(only))[:10])}.")
    table = {"columns":[key,"metric",f"{name_a} mean",f"{name_b} mean","difference (B-A)","percent change %",f"{name_a} std",f"{name_b} std",f"{name_a} n",f"{name_b} n","presence"],
             "rows": rows[:200]}
    return {"table": table, "chart": None, "explanation": text, "recommendations": advice,
            "notes":["Difference may be noise when there is only one value per item."] if not repeated else []}


def battery_life(df, group_by, current_ma=None, power_mw=None, voltage_v=None, capacity_mah=2000, usable_fraction=0.8):
    """Estimate battery life. Formula: life_h = capacity_mAh * usable_fraction / avg_current_mA."""
    _need(df, group_by)
    if capacity_mah is None or float(capacity_mah) <= 0:
        raise ToolError("Battery capacity must be a positive number (mAh).")
    if usable_fraction is None or not (0 < float(usable_fraction) <= 1):
        raise ToolError("Usable fraction must be between 0 and 1 (e.g. 0.8).")
    capacity_mah = float(capacity_mah)
    usable_fraction = float(usable_fraction)
    assumptions = [f"capacity={_fmt(capacity_mah)} mAh", f"usable_fraction={_fmt(usable_fraction)}"]
    if current_ma:
        _need_numeric(df, current_ma)
        source = current_ma
        cur = df.groupby(group_by)[current_ma].mean()
        assumptions.append(f"average current from column '{current_ma}' (mA)")
    elif power_mw and voltage_v:
        _need_numeric(df, power_mw)
        v = float(voltage_v)
        if v <= 0:
            raise ToolError("Supply voltage must be greater than 0 to convert mW to mA.")
        source = f"{power_mw} @ { _fmt(v) }V"
        cur = (df.groupby(group_by)[power_mw].mean() / v)
        assumptions.append(f"average current converted from '{power_mw}' (mW) / {_fmt(v)} V")
    else:
        raise ToolError("I need a current column (mA), or a power column (mW) plus supply voltage to estimate battery life.")
    cur = cur.dropna()
    if cur.empty or (cur <= 0).any():
        bad = cur[cur <= 0]
        if not bad.empty:
            raise ToolError(f"Cannot estimate battery life because average current is <= 0 for: {', '.join(map(str,bad.index[:5]))}.")
        raise ToolError("No usable current values found.")
    life = (capacity_mah * usable_fraction / cur).sort_values(ascending=False)
    table = pd.DataFrame({group_by: life.index, "avg_current_ma": cur.reindex(life.index).round(3).values,
                          "estimated_life_hours": life.round(2).values})
    formula = "Battery life (hours) = capacity_mAh x usable_fraction / average_current_mA"
    text = (f"Estimated battery life using {formula}. "
            f"Best: {life.index[0]} ({_fmt(life.iloc[0])} hours). "
            f"Lowest: {life.index[-1]} ({_fmt(life.iloc[-1])} hours).")
    advice = [f"{life.index[0]} lasts longest on this estimate ({_fmt(life.iloc[0])} hours)."]
    return {"table": _table(table), "chart": _bar_chart(life, "Estimated battery life (hours)", "hours"),
            "explanation": text, "recommendations": advice,
            "formula": formula, "assumptions": assumptions,
            "estimate_note": "Estimate only. Ignores sleep modes, battery aging, temperature, and real discharge curves."}


def maintenance(df, name, status=None, last_date=None, interval=None, next_date=None,
                today=None, soon_days=30):
    """List equipment that is faulty, overdue, or due soon."""
    _need(df, name, *[c for c in (status, last_date, interval, next_date) if c])
    if not (status or next_date or (last_date and interval)):
        raise ToolError("I need a status column, a next-maintenance date, or last-maintenance date plus interval.")
    for col in (last_date, next_date):
        if col and not pd.api.types.is_datetime64_any_dtype(df[col]):
            raise ToolError(f"Column '{col}' could not be read as dates.")
    today = pd.Timestamp(today or date.today())
    data = df.copy()
    if last_date:                       # keep only the newest record of each item
        data = data.sort_values(last_date).drop_duplicates(name, keep="last")
    flagged, unknown = [], []
    for _, row in data.iterrows():
        reasons, priority, due = [], None, pd.NaT
        if status and pd.notna(row[status]):
            value = str(row[status]).strip().lower()
            if re.search(BAD_STATUS, value) and not re.search(GOOD_STATUS, value):
                reasons.append(f"status is '{row[status]}'")
                priority = 1
        if next_date and pd.notna(row[next_date]):
            due = row[next_date]
        elif last_date and interval and pd.notna(row[last_date]) and pd.notna(row[interval]):
            due = row[last_date] + pd.Timedelta(days=float(row[interval]))
        if pd.notna(due):
            left = (due.normalize() - today.normalize()).days
            if left < 0:
                reasons.append(f"overdue by {-left} days")
                priority = priority or 2
            elif left <= soon_days:
                reasons.append(f"due in {left} days")
                priority = priority or 3
        elif next_date or last_date:
            unknown.append(str(row[name]))
        if reasons:
            label = {1: "High", 2: "High", 3: "Soon"}[priority]
            flagged.append((priority, due, [str(row[name]), label, "; ".join(reasons),
                                            "unknown" if pd.isna(due) else due.strftime("%Y-%m-%d")]))
    flagged.sort(key=lambda f: (f[0], f[1] if pd.notna(f[1]) else pd.Timestamp.max))
    rows = [f[2] for f in flagged]
    text = (f"Checked {len(data)} item(s) against {today:%Y-%m-%d}. {len(rows)} need attention "
            f"(bad status, overdue, or due within {soon_days} days).")
    if unknown:
        text += f" Due date could not be determined for: {', '.join(unknown)}."
    high = [r[0] for r in rows if r[1] == "High"]
    advice = [f"Schedule service now for: {', '.join(high)}."] if high else []
    soon = [r[0] for r in rows if r[1] == "Soon"]
    if soon:
        advice.append(f"Plan ahead for: {', '.join(soon)}.")
    return {"table": {"columns": [name, "priority", "reason", "due date"], "rows": rows},
            "chart": None, "explanation": text, "recommendations": advice}


TOOLS = {f.__name__: f for f in (performance, aggregate, failure_rate, trend, anomalies, maintenance, battery_life)}
