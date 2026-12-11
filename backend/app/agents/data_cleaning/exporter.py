"""Formula-injection-safe export engine for Excel, CSV, TSV, TXT, JSON, and SQL Server staging."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import get_settings
from app.security.crypto import sanitize_spreadsheet_cell


def _sanitize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    sanitized = df.copy()
    for col in sanitized.columns:
        sanitized[col] = sanitized[col].map(sanitize_spreadsheet_cell)
    return sanitized


def export_cleaning_package(
    *,
    job_id: str,
    cleaned_rows: list[dict[str, Any]],
    rejected_rows: list[dict[str, Any]],
    review_rows: list[dict[str, Any]],
    duplicate_rows: list[dict[str, Any]],
    quality_summary: dict[str, Any],
    audit_rows: list[dict[str, Any]],
    export_format: str = "xlsx",
) -> list[dict[str, Any]]:
    """Generate formula-injection-protected output files in storage/exports/<job_id>/."""
    settings = get_settings()
    out_dir = settings.storage_path / "exports" / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    generated: list[dict[str, Any]] = []

    datasets = [
        ("Cleaned_Data", cleaned_rows),
        ("Rejected_Records", rejected_rows),
        ("Review_Required", review_rows),
        ("Duplicate_Records", duplicate_rows),
        ("Data_Quality_Report", [quality_summary]),
        ("Processing_Audit_Report", audit_rows),
    ]

    fmt = export_format.lower()
    for base_name, rows in datasets:
        df = pd.DataFrame(rows) if rows else pd.DataFrame([{"note": "No records in this category"}])
        if fmt == "json":
            file_path = out_dir / f"{base_name}.json"
            file_path.write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
        elif fmt in {"csv", "tsv", "txt"}:
            sep = "\t" if fmt == "tsv" else "|" if fmt == "txt" else ","
            file_path = out_dir / f"{base_name}.{fmt}"
            _sanitize_dataframe(df).to_csv(file_path, sep=sep, index=False, encoding="utf-8")
        else:
            file_path = out_dir / f"{base_name}.xlsx"
            _sanitize_dataframe(df).to_excel(file_path, index=False, engine="openpyxl")

        generated.append({
            "export_type": fmt,
            "file_name": file_path.name,
            "file_path": str(file_path),
            "record_count": len(rows),
        })

    return generated
