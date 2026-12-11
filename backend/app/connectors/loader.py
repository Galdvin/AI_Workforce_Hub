"""Multi-source data connectors: CSV, TSV, TXT, XLSX, XLS, JSON, XML, SQL Server, REST API, Folders."""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as DefusedET
import httpx
import openpyxl
import pandas as pd
import xlrd
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.security.crypto import ensure_safe_path, validate_external_url


class ConnectorError(Exception):
    """Raised when a data source cannot be read or validated."""


def list_excel_sheets(file_path: Path) -> list[str]:
    ext = file_path.suffix.lower()
    if ext == ".xlsx":
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        sheets = list(wb.sheetnames)
        wb.close()
        return sheets
    if ext == ".xls":
        book = xlrd.open_workbook(str(file_path))
        return book.sheet_names()
    return []


def load_dataframe_from_file(
    file_path: Path,
    source_format: str | None = None,
    sheet_name: str | None = None,
    selected_columns: list[str] | None = None,
    max_rows: int | None = None,
) -> pd.DataFrame:
    """Load structured/semi-structured file into a Pandas DataFrame safely."""
    fmt = (source_format or file_path.suffix.lstrip(".")).lower()

    if fmt == "csv":
        df = pd.read_csv(file_path, dtype=str, keep_default_na=False, nrows=max_rows)
    elif fmt == "tsv":
        df = pd.read_csv(file_path, sep="\t", dtype=str, keep_default_na=False, nrows=max_rows)
    elif fmt == "txt":
        raw_lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if max_rows is not None:
            raw_lines = raw_lines[:max_rows]
        if raw_lines and ("\t" in raw_lines[0] or "|" in raw_lines[0]):
            sep = "\t" if "\t" in raw_lines[0] else "|"
            df = pd.read_csv(io.StringIO("\n".join(raw_lines)), sep=sep, dtype=str, keep_default_na=False)
        else:
            df = pd.DataFrame({"text_line": [line for line in raw_lines if line.strip()]})
    elif fmt == "xlsx":
        df = pd.read_excel(
            file_path,
            sheet_name=sheet_name or 0,
            dtype=str,
            keep_default_na=False,
            engine="openpyxl",
            nrows=max_rows,
        )
    elif fmt == "xls":
        df = pd.read_excel(
            file_path,
            sheet_name=sheet_name or 0,
            dtype=str,
            keep_default_na=False,
            engine="xlrd",
            nrows=max_rows,
        )
    elif fmt == "json":
        raw = json.loads(file_path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(raw, dict):
            for key in ("records", "data", "items", "rows", "results"):
                if isinstance(raw.get(key), list):
                    raw = raw[key]
                    break
            else:
                raw = [raw]
        if max_rows is not None:
            raw = raw[:max_rows]
        df = pd.json_normalize(raw).fillna("").astype(str)
    elif fmt == "xml":
        # defusedxml prevents XXE and billion-laughs attacks
        tree = DefusedET.parse(str(file_path))
        root = tree.getroot()
        rows: list[dict[str, str]] = []
        for child in list(root)[: max_rows or len(list(root))]:
            row = {sub.tag: (sub.text or "") for sub in list(child)}
            if not row and child.attrib:
                row = dict(child.attrib)
            if row:
                rows.append(row)
        df = pd.DataFrame(rows).fillna("").astype(str)
    else:
        raise ConnectorError(f"Unsupported file format: {fmt}")

    df.columns = [str(c).strip() for c in df.columns]
    if selected_columns:
        valid_cols = [c for c in selected_columns if c in df.columns]
        if valid_cols:
            df = df[valid_cols]
    return df


def load_from_folder(folder_path: str, pattern: str = "*.csv", max_rows_per_file: int | None = None) -> pd.DataFrame:
    """Load and concatenate multiple matching files from an approved local or network folder."""
    p = Path(folder_path)
    if not p.exists() or not p.is_dir():
        raise ConnectorError(f"Folder not accessible: {folder_path}")
    frames: list[pd.DataFrame] = []
    for f in sorted(p.glob(pattern)):
        if f.is_file():
            df = load_dataframe_from_file(f, max_rows=max_rows_per_file)
            df["_source_file"] = f.name
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).fillna("")


def load_from_rest_api(
    url: str,
    headers: dict[str, str] | None = None,
    timeout_seconds: int = 30,
    allow_private: bool = False,
) -> pd.DataFrame:
    """Fetch JSON records from a REST API endpoint with SSRF validation."""
    safe_url = validate_external_url(url, allow_private=allow_private)
    with httpx.Client(timeout=timeout_seconds) as client:
        resp = client.get(safe_url, headers=headers or {})
        resp.raise_for_status()
        payload = resp.json()
    if isinstance(payload, dict):
        for k in ("data", "records", "items", "results"):
            if isinstance(payload.get(k), list):
                payload = payload[k]
                break
        else:
            payload = [payload]
    if not isinstance(payload, list):
        raise ConnectorError("REST API response is not a JSON array or record object.")
    return pd.json_normalize(payload).fillna("").astype(str)


def test_sql_server_connection(connection_url: str) -> dict[str, Any]:
    """Test read-only SQL connectivity using SELECT 1."""
    eng = create_engine(connection_url, pool_pre_ping=True)
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"ok": True, "message": "Connection succeeded"}
    finally:
        eng.dispose()


def load_from_sql_table(
    connection_url: str,
    schema_name: str,
    object_name: str,
    limit: int = 10000,
) -> pd.DataFrame:
    """Safely read from an approved SQL Server table/view with identifier validation."""
    import re

    ident_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
    if not ident_re.match(schema_name) or not ident_re.match(object_name):
        raise ConnectorError("Invalid SQL schema or table identifier.")
    eng = create_engine(connection_url, pool_pre_ping=True)
    try:
        dialect = eng.dialect.name
        if "mssql" in dialect:
            stmt = text(f"SELECT TOP (:lim) * FROM [{schema_name}].[{object_name}]")
        else:
            stmt = text(f'SELECT * FROM "{object_name}" LIMIT :lim')
        with eng.connect() as conn:
            df = pd.read_sql(stmt, conn, params={"lim": int(limit)})
        return df.fillna("").astype(str)
    finally:
        eng.dispose()


def resolve_uploaded_file(relative_or_name: str) -> Path:
    settings = get_settings()
    uploads_dir = settings.storage_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    return ensure_safe_path(uploads_dir, relative_or_name)
