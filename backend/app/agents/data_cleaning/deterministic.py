"""Deterministic rule-based data cleaning functions (text, numeric, date, URL/contact, nulls)."""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

DEFAULT_NULL_PLACEHOLDERS = {
    "", "null", "none", "n/a", "na", "not available", "undefined", "unknown", "nil", "--",
}

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff\u00ad]")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"[ \t\r\n]+")
_REPEATED_PUNCT_RE = re.compile(r"([!?,.;:])\1{2,}")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MOJIBAKE_MAP = {
    "Ã©": "é", "Ã¨": "è", "Ã¡": "á", "Ã³": "ó", "Ã±": "ñ", "Ã¼": "ü",
    "Ã¶": "ö", "Ã¤": "ä", "â€™": "'", "â€œ": '"', "â€": '"', "â€“": "-", "â€”": "-",
    "Â ": " ",
}
_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY", "د.إ": "AED"}
_CURRENCY_CODE_RE = re.compile(r"\b(USD|EUR|GBP|INR|AED|SAR|SGD|THB|JPY|AUD|CAD)\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def is_null_placeholder(value: Any, extra_placeholders: set[str] | None = None) -> bool:
    if value is None:
        return True
    s = str(value).strip().lower()
    pool = DEFAULT_NULL_PLACEHOLDERS | ({p.strip().lower() for p in extra_placeholders} if extra_placeholders else set())
    return s in pool


def repair_encoding_corruption(text: str) -> str:
    for bad, good in _MOJIBAKE_MAP.items():
        if bad in text:
            text = text.replace(bad, good)
    return text


def clean_text_value(
    value: Any,
    *,
    strip_html: bool = True,
    normalize_quotes: bool = True,
    collapse_repeated_punct: bool = True,
    abbreviations: dict[str, str] | None = None,
    null_placeholders: set[str] | None = None,
    null_replacement: str = "",
) -> tuple[str, list[str]]:
    """Deterministically clean text while preserving brand names, URLs, emails, and coordinates."""
    if is_null_placeholder(value, null_placeholders):
        raw_str = "" if value is None else str(value).strip()
        if raw_str and raw_str != null_replacement:
            return null_replacement, ["normalized_null_placeholder"]
        return null_replacement, []

    original = str(value)
    changes: list[str] = []
    text = original

    fixed_enc = repair_encoding_corruption(text)
    if fixed_enc != text:
        text = fixed_enc
        changes.append("repaired_encoding")

    norm = unicodedata.normalize("NFKC", text)
    if norm != text:
        text = norm
        changes.append("normalized_unicode")

    if "&" in text:
        decoded = html.unescape(text)
        if decoded != text:
            text = decoded
            changes.append("decoded_html_entities")

    if strip_html and _HTML_TAG_RE.search(text):
        soup = BeautifulSoup(text, "lxml")
        stripped = soup.get_text(separator=" ")
        if stripped != text:
            text = stripped
            changes.append("removed_html_tags")

    no_zw = _ZERO_WIDTH_RE.sub("", _CONTROL_CHAR_RE.sub("", text))
    if no_zw != text:
        text = no_zw
        changes.append("removed_invisible_control_chars")

    if normalize_quotes:
        q_fixed = (
            text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
            .replace('\\"', '"').replace("\\'", "'")
        )
        if q_fixed != text:
            text = q_fixed
            changes.append("normalized_quotes")

    if collapse_repeated_punct and not text.lower().startswith(("http://", "https://")):
        p_fixed = _REPEATED_PUNCT_RE.sub(r"\1", text)
        if p_fixed != text:
            text = p_fixed
            changes.append("collapsed_repeated_punctuation")

    if abbreviations:
        for abbr, full in abbreviations.items():
            pattern = re.compile(rf"\b{re.escape(abbr)}\b", re.IGNORECASE)
            replaced = pattern.sub(full, text)
            if replaced != text:
                text = replaced
                changes.append(f"expanded_abbr:{abbr}")

    ws_fixed = _MULTI_SPACE_RE.sub(" ", text).strip()
    if ws_fixed != text:
        text = ws_fixed
        changes.append("normalized_whitespace")

    return text, changes


def clean_numeric_value(
    value: Any,
    *,
    allow_negative: bool = False,
    max_decimals: int = 2,
) -> dict[str, Any]:
    """Parse numeric string, preserve currency info without guessing exchange rates."""
    if is_null_placeholder(value):
        return {"value": None, "currency": None, "valid": True, "changes": [], "error": None}

    raw = str(value).strip()
    currency = None
    for sym, code in _CURRENCY_SYMBOLS.items():
        if sym in raw:
            currency = code
            raw = raw.replace(sym, "")
            break
    if not currency:
        m = _CURRENCY_CODE_RE.search(raw)
        if m:
            currency = m.group(1).upper()
            raw = _CURRENCY_CODE_RE.sub("", raw)

    normalized = raw.replace(",", "").strip()
    try:
        num = round(float(normalized), max_decimals)
    except ValueError:
        return {"value": None, "currency": currency, "valid": False, "changes": [], "error": f"Invalid numeric value: {value}"}

    if not allow_negative and num < 0:
        return {"value": num, "currency": currency, "valid": False, "changes": [], "error": "Negative value prohibited"}

    changes = ["parsed_numeric"] if str(value).strip() != str(num) else []
    return {"value": num, "currency": currency, "valid": True, "changes": changes, "error": None}


def clean_date_value(
    value: Any,
    *,
    configured_formats: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and standardize unambiguous dates into ISO-8601 without guessing ambiguous formats."""
    if is_null_placeholder(value):
        return {"value": None, "valid": True, "changes": [], "error": None}

    raw = str(value).strip()
    # Unambiguous ISO first
    iso_formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"]
    if configured_formats:
        formats = configured_formats + iso_formats
    else:
        formats = iso_formats + ["%d-%b-%Y", "%d %b %Y", "%b %d, %Y"]

    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            iso = dt.date().isoformat() if "%H" not in fmt else dt.isoformat()
            changes = ["standardized_date"] if iso != raw else []
            return {"value": iso, "valid": True, "changes": changes, "error": None}
        except ValueError:
            continue

    # Detect ambiguous DD/MM vs MM/DD when both parts <= 12 and no format configured
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", raw)
    if m and not configured_formats:
        p1, p2 = int(m.group(1)), int(m.group(2))
        if p1 <= 12 and p2 <= 12:
            return {"value": raw, "valid": False, "changes": [], "error": "Ambiguous date format requires configured locale/format"}
        fmt = "%d/%m/%Y" if "/" in raw and p1 > 12 else "%m/%d/%Y" if "/" in raw else "%d-%m-%Y" if p1 > 12 else "%m-%d-%Y"
        try:
            dt = datetime.strptime(raw, fmt)
            return {"value": dt.date().isoformat(), "valid": True, "changes": ["standardized_date"], "error": None}
        except ValueError:
            pass

    return {"value": raw, "valid": False, "changes": [], "error": f"Invalid or unsupported calendar date: {raw}"}


def validate_url_syntax(value: str) -> bool:
    if is_null_placeholder(value):
        return True
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def validate_email_syntax(value: str) -> bool:
    if is_null_placeholder(value):
        return True
    return bool(_EMAIL_RE.match(value.strip()))


def normalize_phone(value: str) -> tuple[str, bool]:
    if is_null_placeholder(value):
        return "", True
    raw = str(value).strip()
    plus = "+" if raw.startswith("+") else ""
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 7 or len(digits) > 15:
        return raw, False
    return f"{plus}{digits}", True
