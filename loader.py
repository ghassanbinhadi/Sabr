"""Reads CSV / TSV / Excel / JSON files and cleans them. Every change is reported."""
import csv
import io
import re
from pathlib import Path

import pandas as pd

EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".json"}
MISSING = {"", "-", "--", "n/a", "na", "nan", "null", "none", "?"}
NUMBER = re.compile(r"^([-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*([A-Za-z%°µΩ/]*)$")


def _read_raw(name: str, data: bytes) -> dict:
    """Return {dataset_name: DataFrame}. Excel files give one dataset per sheet."""
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    if ext not in EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Use CSV, TSV, Excel (.xlsx) or JSON.")
    if ext in {".xlsx", ".xlsm"}:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
        sheets = {k: v for k, v in sheets.items() if not v.empty}
        if len(sheets) == 1:
            return {stem: next(iter(sheets.values()))}
        return {f"{stem}_{sheet}": frame for sheet, frame in sheets.items()}
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    if ext == ".json":
        return {stem: pd.read_json(io.StringIO(text))}
    # detect comma, semicolon or tab, then use the fast parser (large Kaggle files)
    try:
        separator = csv.Sniffer().sniff(text[:20000].rsplit("\n", 1)[0], delimiters=",;\t|").delimiter
    except csv.Error:
        separator = ","
    return {stem: pd.read_csv(io.StringIO(text), sep=separator, low_memory=False)}


def _to_number(column: pd.Series):
    """Convert text such as '1,200' or '45 mA' to numbers, only when it is safe."""
    text = column.dropna().astype(str).str.strip()
    text = text[~text.str.lower().isin(MISSING)]
    if text.empty:
        return None
    matches = [NUMBER.match(v) for v in text]
    good = [m for m in matches if m and re.search(r"\d", m.group(1))]
    if len(good) / len(text) < 0.8:
        return None
    units = {m.group(2) for m in good if m.group(2)}
    if len(units) > 1:          # mixed units (mA and A) must not be merged
        return None
    values = {i: float(m.group(1).replace(",", ""))
              for i, m in zip(text.index, matches) if m and re.search(r"\d", m.group(1))}
    return pd.Series(values, dtype=float).reindex(column.index), len(text) - len(good)


def clean(frame: pd.DataFrame):
    notes = []
    frame = frame.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    frame.columns = [str(c).strip() for c in frame.columns]
    for col in frame.columns:
        series = frame[col]
        # Unix timestamps in seconds (common in IoT exports) become real dates
        if (re.fullmatch(r"ts|time|timestamp|epoch|unix_?time", col, re.I) and pd.api.types.is_numeric_dtype(series)
                and series.dropna().between(9e8, 4e9).all()):
            frame[col] = pd.to_datetime(series, unit="s")
            notes.append(f"{col}: read as Unix time (UTC)")
            continue
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        series = series.map(lambda v: v.strip() if isinstance(v, str) else v)
        frame[col] = series
        if re.search(r"date|time\s*stamp|timestamp|datetime", col, re.I):
            parsed = pd.to_datetime(series, errors="coerce", format="mixed")
            if parsed.notna().mean() >= 0.8:
                bad = int((parsed.isna() & series.notna()).sum())
                if bad:
                    notes.append(f"{col}: {bad} unreadable date(s) ignored")
                frame[col] = parsed
                continue
        converted = _to_number(series)
        if converted:
            frame[col], bad = converted
            if bad:
                notes.append(f"{col}: {bad} non-numeric value(s) ignored")
    return frame, notes


IMPOSSIBLE_RULES = {
    "negative": ("power", "current", "time", "latency", "duration", "energy", "voltage", "capacity", "size", "count", "failures", "total"),
    "percent": ("percent", "pct", "rate", "load", "humidity"),
    "temperature_c": ("temperature_c", "temp_c", "celsius"),
}


def quality_report(frame: pd.DataFrame):
    """Report data quality issues. Findings come only from the loaded data."""
    report = {"rows": int(len(frame)), "columns": [], "duplicate_rows": int(frame.duplicated().sum())}
    now = pd.Timestamp.now()
    for col in frame.columns:
        series = frame[col]
        missing = int(series.isna().sum())
        constant = bool(series.dropna().nunique() <= 1)
        mixed_units = False
        impossible = 0
        examples = []
        name = str(col).lower()
        # mixed units: numeric-looking strings with >1 unit
        if not pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_datetime64_any_dtype(series):
            text = series.dropna().astype(str).str.strip()
            matches = [NUMBER.match(v) for v in text if re.search(r"\d", v)]
            good = [m for m in matches if m]
            units = {m.group(2) for m in good if m.group(2)}
            mixed_units = len(units) > 1
        # impossible readings
        if pd.api.types.is_numeric_dtype(series):
            vals = series.dropna()
            if any(k in name for k in IMPOSSIBLE_RULES["negative"]):
                bad = vals < 0
                impossible += int(bad.sum())
                examples += [str(v) for v in vals[bad].head(3).tolist()]
            if any(k in name for k in IMPOSSIBLE_RULES["percent"]) or name.endswith("_percent") or name.endswith("_pct"):
                bad = (vals < 0) | (vals > 100)
                impossible += int(bad.sum())
                examples += [str(v) for v in vals[bad].head(3).tolist()]
            if any(name == k or name.endswith(k) for k in IMPOSSIBLE_RULES["temperature_c"]) or ("temperature" in name and "c" in name):
                bad = (vals < -90) | (vals > 150)
                impossible += int(bad.sum())
                examples += [str(v) for v in vals[bad].head(3).tolist()]
        if pd.api.types.is_datetime64_any_dtype(series):
            bad = series.dropna() > now
            impossible += int(bad.sum())
            examples += [str(v) for v in series[bad].head(3).astype(str).tolist()]
        report["columns"].append({
            "name": str(col),
            "missing": missing,
            "missing_pct": round(missing / len(frame) * 100, 2) if len(frame) else 0,
            "constant": constant,
            "mixed_units": mixed_units,
            "impossible": impossible,
            "impossible_examples": examples[:3],
        })
    report["issues"] = sum(1 for c in report["columns"] if c["missing"] or c["constant"] or c["mixed_units"] or c["impossible"]) + (1 if report["duplicate_rows"] else 0)
    return report


def apply_cleaning(frame: pd.DataFrame, options: dict):
    """Create a cleaned copy. Original is never modified."""
    out = frame.copy()
    log = []
    if options.get("drop_duplicates"):
        before = len(out)
        out = out.drop_duplicates()
        n = before - len(out)
        if n:
            log.append(f"Removed {n} duplicate row(s).")
    if options.get("drop_impossible"):
        mask = pd.Series(False, index=out.index)
        now = pd.Timestamp.now()
        for col in out.columns:
            series = out[col]
            name = str(col).lower()
            bad = pd.Series(False, index=out.index)
            if pd.api.types.is_numeric_dtype(series):
                if any(k in name for k in IMPOSSIBLE_RULES["negative"]):
                    bad = bad | (series < 0)
                if any(k in name for k in IMPOSSIBLE_RULES["percent"]) or name.endswith("_percent") or name.endswith("_pct"):
                    bad = bad | (series < 0) | (series > 100)
                if any(name == k or name.endswith(k) for k in IMPOSSIBLE_RULES["temperature_c"]) or ("temperature" in name and "c" in name):
                    bad = bad | (series < -90) | (series > 150)
            if pd.api.types.is_datetime64_any_dtype(series):
                bad = bad | (series > now)
            bad = bad.fillna(False)
            if bad.any():
                log.append(f"Removed {int(bad.sum())} row(s) with impossible values in '{col}'.")
                mask = mask | bad
        out = out[~mask]
    fill = options.get("fill_missing")
    if fill == "median":
        for col in out.columns:
            if pd.api.types.is_numeric_dtype(out[col]):
                n = int(out[col].isna().sum())
                if n:
                    out[col] = out[col].fillna(out[col].median())
                    log.append(f"Filled {n} missing value(s) in '{col}' with median ({_fmt_safe(out[col].median())}).")
    elif fill == "leave" or not fill:
        pass
    out = out.reset_index(drop=True)
    if not log:
        log.append("No changes applied.")
    return out, log


def _fmt_safe(v):
    try:
        if pd.isna(v):
            return "n/a"
        return f"{float(v):,.2f}".rstrip("0").rstrip(".")
    except Exception:
        return str(v)


def load(name: str, data: bytes) -> dict:
    """Return {dataset_name: (DataFrame, notes)}."""
    result = {}
    for key, frame in _read_raw(name, data).items():
        frame, notes = clean(frame)
        if frame.empty:
            raise ValueError(f"'{name}' has no data rows.")
        result[key] = (frame, notes)
    return result
