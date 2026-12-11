"""Data Profiling Engine using Pandas, Polars (when large), and Lingua language detection."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

import pandas as pd
from lingua import Language, LanguageDetectorBuilder

# Build lightweight detector once for common enterprise & travel languages
_DETECTOR = LanguageDetectorBuilder.from_languages(
    Language.ENGLISH,
    Language.SPANISH,
    Language.FRENCH,
    Language.GERMAN,
    Language.ITALIAN,
    Language.PORTUGUESE,
    Language.ARABIC,
    Language.HINDI,
    Language.JAPANESE,
    Language.CHINESE,
    Language.RUSSIAN,
    Language.THAI,
).build()

NULL_TOKENS = {"", "null", "none", "n/a", "na", "not available", "undefined", "unknown", "-"}
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INT_RE = re.compile(r"^-?\d[\d,]*$")
_FLOAT_RE = re.compile(r"^-?[$€£₹]?\s?\d[\d,]*(\.\d+)?$")
_DATE_RE = re.compile(r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})")
_URL_RE = re.compile(r"^https?://", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def detect_language_code(text: str) -> str:
    if not text or len(text.strip()) < 12:
        return "unknown"
    try:
        lang = _DETECTOR.detect_language_of(text[:400])
        return lang.iso_code_639_1.name.lower() if lang else "unknown"
    except Exception:
        return "unknown"


def _infer_series_type(values: list[str]) -> str:
    non_empty = [v.strip() for v in values if v.strip().lower() not in NULL_TOKENS]
    if not non_empty:
        return "empty"
    sample = non_empty[:200]
    n = len(sample)
    if sum(1 for v in sample if _EMAIL_RE.match(v)) / n >= 0.7:
        return "email"
    if sum(1 for v in sample if _URL_RE.match(v)) / n >= 0.7:
        return "url"
    if sum(1 for v in sample if _INT_RE.match(v)) / n >= 0.8:
        return "integer"
    if sum(1 for v in sample if _FLOAT_RE.match(v)) / n >= 0.8:
        return "numeric"
    if sum(1 for v in sample if _DATE_RE.match(v)) / n >= 0.7:
        return "date"
    return "string"


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Profile dataset columns, types, nulls, duplicates, languages, distributions, and candidate keys."""
    total_records = int(len(df))
    total_columns = int(len(df.columns))
    column_profiles: list[dict[str, Any]] = []
    overall_lang_counts: Counter[str] = Counter()
    anomalies: list[dict[str, Any]] = []
    candidate_keys: list[str] = []

    total_cells = max(total_records * max(total_columns, 1), 1)
    non_null_cells = 0

    for col in df.columns:
        raw_vals = [str(v) if v is not None else "" for v in df[col].tolist()]
        null_count = sum(1 for v in raw_vals if v.strip().lower() in NULL_TOKENS)
        empty_count = sum(1 for v in raw_vals if v.strip() == "")
        non_empty = [v for v in raw_vals if v.strip().lower() not in NULL_TOKENS]
        non_null_cells += len(non_empty)
        unique_count = len(set(non_empty))
        duplicate_count = max(len(non_empty) - unique_count, 0)
        invalid_char_count = sum(1 for v in raw_vals if _CONTROL_RE.search(v))
        detected_type = _infer_series_type(raw_vals)

        if total_records > 0 and unique_count == total_records and null_count == 0:
            candidate_keys.append(col)

        col_langs: Counter[str] = Counter()
        if detected_type == "string":
            for v in non_empty[:100]:
                lang = detect_language_code(v)
                col_langs[lang] += 1
                overall_lang_counts[lang] += 1

        min_val = None
        max_val = None
        numeric_stats: dict[str, float] | None = None
        if detected_type in {"integer", "numeric"} and non_empty:
            nums = []
            for v in non_empty:
                cleaned = re.sub(r"[$€£₹,\s]", "", v)
                try:
                    nums.append(float(cleaned))
                except ValueError:
                    pass
            if nums:
                s_nums = pd.Series(nums)
                min_val = str(round(float(s_nums.min()), 4))
                max_val = str(round(float(s_nums.max()), 4))
                numeric_stats = {
                    "min": round(float(s_nums.min()), 4),
                    "max": round(float(s_nums.max()), 4),
                    "mean": round(float(s_nums.mean()), 4),
                    "median": round(float(s_nums.median()), 4),
                }
        elif non_empty:
            lengths = [len(v) for v in non_empty]
            min_val = f"len:{min(lengths)}"
            max_val = f"len:{max(lengths)}"

        completeness_pct = round((len(non_empty) / max(total_records, 1)) * 100, 2)
        if completeness_pct < 70.0 and total_records > 0:
            anomalies.append({
                "column": col,
                "type": "low_completeness",
                "message": f"Column '{col}' completeness is {completeness_pct}% ({null_count} missing/placeholder values).",
            })
        if invalid_char_count > 0:
            anomalies.append({
                "column": col,
                "type": "invalid_control_chars",
                "message": f"Column '{col}' has {invalid_char_count} values with control/invisible characters.",
            })

        column_profiles.append({
            "column_name": col,
            "detected_type": detected_type,
            "total_count": total_records,
            "null_count": null_count,
            "empty_count": empty_count,
            "unique_count": unique_count,
            "duplicate_count": duplicate_count,
            "invalid_char_count": invalid_char_count,
            "completeness_pct": completeness_pct,
            "min_value": min_val,
            "max_value": max_val,
            "numeric_stats": numeric_stats,
            "language_distribution": dict(col_langs),
            "sample_values": non_empty[:5],
        })

    data_completeness = round((non_null_cells / total_cells) * 100, 2)
    return {
        "summary": {
            "total_records": total_records,
            "total_columns": total_columns,
            "column_names": list(df.columns),
            "data_completeness_pct": data_completeness,
            "candidate_primary_keys": candidate_keys,
            "anomaly_count": len(anomalies),
        },
        "column_profiles": column_profiles,
        "language_distribution": dict(overall_lang_counts),
        "anomalies": anomalies,
    }
