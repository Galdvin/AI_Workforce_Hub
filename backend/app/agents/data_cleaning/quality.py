"""Data Quality Scoring Engine with configurable weights and critical-failure gate."""
from __future__ import annotations

from typing import Any

from app.agents.data_cleaning.deterministic import is_null_placeholder

DEFAULT_WEIGHTS = {
    "completeness": 0.25,
    "validity": 0.25,
    "consistency": 0.20,
    "uniqueness": 0.15,
    "language_format": 0.15,
}


def compute_quality_metrics(
    *,
    original_rows: list[dict[str, Any]],
    cleaned_rows: list[dict[str, Any]],
    validation_issues: list[dict[str, Any]],
    duplicate_row_count: int,
    format_issue_count: int,
    threshold: float = 95.0,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    w = weights or DEFAULT_WEIGHTS
    total_rows = max(len(cleaned_rows), 1)
    cols = list(cleaned_rows[0].keys()) if cleaned_rows else []
    total_cells = max(total_rows * max(len(cols), 1), 1)

    orig_non_null = sum(
        1 for r in original_rows for c in cols if not is_null_placeholder(r.get(c, ""))
    )
    clean_non_null = sum(
        1 for r in cleaned_rows for c in cols if not is_null_placeholder(r.get(c, ""))
    )

    completeness = round((clean_non_null / total_cells) * 100.0, 2)
    orig_completeness = round((orig_non_null / total_cells) * 100.0, 2)

    error_rows = {
        iss["row_index"]
        for iss in validation_issues
        if iss.get("severity") in {"Error", "Critical"}
    }
    warning_rows = {
        iss["row_index"]
        for iss in validation_issues
        if iss.get("severity") == "Warning"
    }
    critical_rows = {
        iss["row_index"]
        for iss in validation_issues
        if iss.get("severity") == "Critical"
    }

    validity = round(((total_rows - len(error_rows)) / total_rows) * 100.0, 2)
    consistency = round(((total_rows - len(warning_rows)) / total_rows) * 100.0, 2)
    uniqueness = round(((total_rows - min(duplicate_row_count, total_rows)) / total_rows) * 100.0, 2)
    language_format = round(((total_cells - min(format_issue_count, total_cells)) / total_cells) * 100.0, 2)

    final_score = round(
        completeness * w["completeness"]
        + validity * w["validity"]
        + consistency * w["consistency"]
        + uniqueness * w["uniqueness"]
        + language_format * w["language_format"],
        2,
    )

    orig_validity = max(0.0, validity - 10.0) if format_issue_count > 0 else validity
    orig_lang = round(max(0.0, language_format - min(25.0, (format_issue_count / total_cells) * 100.0)), 2)
    original_score = round(
        orig_completeness * w["completeness"]
        + orig_validity * w["validity"]
        + consistency * w["consistency"]
        + uniqueness * w["uniqueness"]
        + orig_lang * w["language_format"],
        2,
    )

    passed_threshold = (final_score >= threshold) and (len(critical_rows) == 0)

    column_metrics: dict[str, dict[str, Any]] = {}
    for c in cols:
        non_null_c = sum(1 for r in cleaned_rows if not is_null_placeholder(r.get(c, "")))
        col_errors = sum(1 for iss in validation_issues if iss.get("column_name") == c and iss.get("severity") in {"Error", "Critical"})
        column_metrics[c] = {
            "completeness_pct": round((non_null_c / total_rows) * 100.0, 2),
            "validation_errors": col_errors,
        }

    return {
        "completeness_score": completeness,
        "validity_score": validity,
        "consistency_score": consistency,
        "uniqueness_score": uniqueness,
        "language_format_score": language_format,
        "overall_original_score": original_score,
        "overall_final_score": final_score,
        "improvement": round(final_score - original_score, 2),
        "passed_threshold": passed_threshold,
        "critical_failure_rows": len(critical_rows),
        "column_metrics": column_metrics,
    }
