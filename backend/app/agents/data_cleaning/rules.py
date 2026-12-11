"""Configurable Data Validation Rule Engine & Built-in Hotel/OTA Validation Templates."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.agents.data_cleaning.deterministic import (
    clean_date_value,
    clean_numeric_value,
    is_null_placeholder,
    validate_email_syntax,
    validate_url_syntax,
)
from app.agents.data_cleaning.profiler import detect_language_code

OTA_PRICE_STATUSES = {
    "Available",
    "Out of Stock",
    "Not Found",
    "Extraction Failed",
    "Access Restricted",
    "Invalid Price",
    "Unknown",
}

SUPPORTED_STAR_CATEGORIES = {"1", "2", "3", "4", "5", "1 Star", "2 Star", "3 Star", "4 Star", "5 Star", "Unrated"}


def evaluate_rule(
    rule: dict[str, Any],
    row: dict[str, Any],
    row_index: int,
    seen_uniques: dict[str, set[str]],
    reference_sets: dict[str, set[str]] | None = None,
) -> dict[str, Any] | None:
    """Safely evaluate a single declarative validation rule against a record (no eval/exec)."""
    rule_type = str(rule.get("rule_type", "")).lower()
    col = rule.get("target_column")
    cfg = rule.get("rule_config", {})
    severity = rule.get("severity", "Warning")
    action = rule.get("action", "FlagReview")
    val = "" if not col else str(row.get(col, "") or "")

    failed = False
    msg = ""

    if rule_type == "mandatory":
        if is_null_placeholder(val):
            failed, msg = True, f"Mandatory field '{col}' is missing or placeholder."

    elif rule_type == "min_length":
        min_len = int(cfg.get("min_length", 1))
        if not is_null_placeholder(val) and len(val.strip()) < min_len:
            failed, msg = True, f"'{col}' length {len(val.strip())} is below minimum {min_len}."

    elif rule_type == "max_length":
        max_len = int(cfg.get("max_length", 255))
        if len(val) > max_len:
            failed, msg = True, f"'{col}' length {len(val)} exceeds maximum {max_len}."

    elif rule_type == "data_type":
        expected = str(cfg.get("expected_type", "string")).lower()
        if not is_null_placeholder(val):
            if expected in {"numeric", "float", "integer"}:
                res = clean_numeric_value(val, allow_negative=bool(cfg.get("allow_negative", True)))
                if not res["valid"]:
                    failed, msg = True, f"'{col}' expected {expected}: {res['error']}"
            elif expected == "date":
                res = clean_date_value(val, configured_formats=cfg.get("formats"))
                if not res["valid"]:
                    failed, msg = True, f"'{col}' expected date: {res['error']}"

    elif rule_type == "regex":
        pattern = str(cfg.get("pattern", ""))
        if not is_null_placeholder(val) and pattern:
            if not re.match(pattern, val):
                failed, msg = True, f"'{col}' does not match required pattern."

    elif rule_type == "allowed_values":
        allowed = {str(x).strip().lower() for x in cfg.get("values", [])}
        if not is_null_placeholder(val) and val.strip().lower() not in allowed:
            failed, msg = True, f"'{col}' value '{val}' is not in allowed values."

    elif rule_type == "prohibited_values":
        prohibited = {str(x).strip().lower() for x in cfg.get("values", [])}
        if val.strip().lower() in prohibited:
            failed, msg = True, f"'{col}' contains prohibited value '{val}'."

    elif rule_type == "numeric_range":
        if not is_null_placeholder(val):
            res = clean_numeric_value(val, allow_negative=True)
            if not res["valid"] or res["value"] is None:
                failed, msg = True, f"'{col}' is not numeric."
            else:
                num = float(res["value"])
                min_v = cfg.get("min")
                max_v = cfg.get("max")
                if (min_v is not None and num < float(min_v)) or (max_v is not None and num > float(max_v)):
                    failed, msg = True, f"'{col}' value {num} outside range [{min_v}, {max_v}]."

    elif rule_type == "date_range":
        if not is_null_placeholder(val):
            res = clean_date_value(val, configured_formats=cfg.get("formats"))
            if not res["valid"]:
                failed, msg = True, f"'{col}' invalid date."
            else:
                dt = datetime.fromisoformat(res["value"])
                if cfg.get("min_date") and dt < datetime.fromisoformat(cfg["min_date"]):
                    failed, msg = True, f"'{col}' date {res['value']} is before {cfg['min_date']}."
                if cfg.get("max_date") and dt > datetime.fromisoformat(cfg["max_date"]):
                    failed, msg = True, f"'{col}' date {res['value']} is after {cfg['max_date']}."

    elif rule_type == "unique":
        if not is_null_placeholder(val):
            key = f"unique:{col}"
            bucket = seen_uniques.setdefault(key, set())
            norm_val = val.strip().lower()
            if norm_val in bucket:
                failed, msg = True, f"Duplicate value '{val}' in unique column '{col}'."
            else:
                bucket.add(norm_val)

    elif rule_type == "composite_unique":
        cols = cfg.get("columns", [])
        if cols:
            comp = "|".join(str(row.get(c, "")).strip().lower() for c in cols)
            key = f"comp:{','.join(cols)}"
            bucket = seen_uniques.setdefault(key, set())
            if comp in bucket:
                failed, msg = True, f"Duplicate composite key ({', '.join(cols)})."
            else:
                bucket.add(comp)

    elif rule_type == "cross_column":
        # e.g. check_out > check_in
        left_col = cfg.get("left_column", col)
        right_col = cfg.get("right_column")
        op = cfg.get("operator", "gt")
        l_val = str(row.get(left_col, "") or "").strip()
        r_val = str(row.get(right_col, "") or "").strip() if right_col else ""
        if l_val and r_val:
            if op == "date_after":
                ld = clean_date_value(l_val)
                rd = clean_date_value(r_val)
                if ld["valid"] and rd["valid"] and ld["value"] <= rd["value"]:
                    failed, msg = True, f"'{left_col}' ({ld['value']}) must be after '{right_col}' ({rd['value']})."
            elif op in {"gt", "gte", "lt", "lte"}:
                ln = clean_numeric_value(l_val, allow_negative=True)
                rn = clean_numeric_value(r_val, allow_negative=True)
                if ln["valid"] and rn["valid"] and ln["value"] is not None and rn["value"] is not None:
                    a, b = float(ln["value"]), float(rn["value"])
                    ok = (a > b) if op == "gt" else (a >= b) if op == "gte" else (a < b) if op == "lt" else (a <= b)
                    if not ok:
                        failed, msg = True, f"Cross-column check failed: {left_col} {op} {right_col}."

    elif rule_type == "conditional":
        when_col = cfg.get("when_column")
        when_val = str(cfg.get("when_equals", "")).strip().lower()
        if str(row.get(when_col, "")).strip().lower() == when_val and is_null_placeholder(val):
            failed, msg = True, f"'{col}' is required when '{when_col}' == '{cfg.get('when_equals')}'."

    elif rule_type == "referential":
        ref_name = cfg.get("reference_set", "")
        allowed_ref = (reference_sets or {}).get(ref_name, set())
        if allowed_ref and not is_null_placeholder(val) and val.strip() not in allowed_ref:
            failed, msg = True, f"'{col}' value '{val}' failed referential integrity ({ref_name})."

    elif rule_type == "language":
        expected_lang = str(cfg.get("expected_language", "en")).lower()
        if not is_null_placeholder(val) and len(val) >= 15:
            detected = detect_language_code(val)
            if detected not in {"unknown", expected_lang}:
                failed, msg = True, f"'{col}' language detected as '{detected}' instead of '{expected_lang}'."

    elif rule_type == "url":
        if not validate_url_syntax(val):
            failed, msg = True, f"'{col}' has invalid URL syntax."

    elif rule_type == "email":
        if not validate_email_syntax(val):
            failed, msg = True, f"'{col}' has invalid email syntax."

    elif rule_type == "coordinate":
        coord_kind = str(cfg.get("kind", "latitude")).lower()
        if not is_null_placeholder(val):
            res = clean_numeric_value(val, allow_negative=True, max_decimals=8)
            if not res["valid"] or res["value"] is None:
                failed, msg = True, f"'{col}' is not a valid coordinate."
            else:
                c = float(res["value"])
                if coord_kind == "latitude" and not (-90.0 <= c <= 90.0):
                    failed, msg = True, f"Latitude {c} out of range [-90, 90]."
                elif coord_kind == "longitude" and not (-180.0 <= c <= 180.0):
                    failed, msg = True, f"Longitude {c} out of range [-180, 180]."
                elif c == 0.0:
                    failed, msg = True, f"Suspicious zero coordinate in '{col}'."

    elif rule_type == "business_rule":
        preset = str(cfg.get("preset", "")).lower()
        if preset == "ota_price_status":
            status_val = str(row.get(cfg.get("status_column", "price_status"), "") or "").strip()
            price_val = str(row.get(cfg.get("price_column", "price"), "") or "").strip()
            if status_val and status_val not in OTA_PRICE_STATUSES:
                failed, msg = True, f"Unsupported OTA price status '{status_val}'."
            elif status_val == "Available" and is_null_placeholder(price_val):
                failed, msg = True, "OTA price marked Available but price is missing."
        elif preset == "hotel_star_category":
            if not is_null_placeholder(val) and val.strip() not in SUPPORTED_STAR_CATEGORIES:
                failed, msg = True, f"Unknown hotel star category '{val}'."

    if not failed:
        return None

    return {
        "row_index": row_index,
        "rule_id": rule.get("rule_id"),
        "rule_name": rule.get("rule_name", rule_type),
        "column_name": col,
        "severity": severity,
        "action_taken": action,
        "message": msg,
        "original_value": val,
    }


def get_builtin_hotel_rules() -> list[dict[str, Any]]:
    """Built-in hotel & OTA validation rules applied when Hotel/OTA template is selected."""
    return [
        {
            "rule_name": "Hotel Name Mandatory",
            "rule_group": "Hotel Master",
            "domain": "Hotel",
            "target_column": "hotel_name",
            "rule_type": "mandatory",
            "severity": "Critical",
            "action": "Reject",
            "rule_config": {},
        },
        {
            "rule_name": "Hotel Latitude Bounds",
            "rule_group": "Geo Coordinates",
            "domain": "Hotel",
            "target_column": "latitude",
            "rule_type": "coordinate",
            "severity": "Error",
            "action": "FlagReview",
            "rule_config": {"kind": "latitude"},
        },
        {
            "rule_name": "Hotel Longitude Bounds",
            "rule_group": "Geo Coordinates",
            "domain": "Hotel",
            "target_column": "longitude",
            "rule_type": "coordinate",
            "severity": "Error",
            "action": "FlagReview",
            "rule_config": {"kind": "longitude"},
        },
        {
            "rule_name": "Hotel Star Category Check",
            "rule_group": "Hotel Master",
            "domain": "Hotel",
            "target_column": "star_rating",
            "rule_type": "business_rule",
            "severity": "Warning",
            "action": "FlagReview",
            "rule_config": {"preset": "hotel_star_category"},
        },
        {
            "rule_name": "OTA Price Non-Negative",
            "rule_group": "OTA Pricing",
            "domain": "Hotel",
            "target_column": "price",
            "rule_type": "numeric_range",
            "severity": "Critical",
            "action": "Quarantine",
            "rule_config": {"min": 0.01, "max": 1000000},
        },
        {
            "rule_name": "Check-out After Check-in",
            "rule_group": "OTA Stay Dates",
            "domain": "Hotel",
            "target_column": "check_out",
            "rule_type": "cross_column",
            "severity": "Error",
            "action": "Quarantine",
            "rule_config": {"left_column": "check_out", "right_column": "check_in", "operator": "date_after"},
        },
        {
            "rule_name": "OTA Price Status Integrity",
            "rule_group": "OTA Pricing",
            "domain": "Hotel",
            "target_column": "price_status",
            "rule_type": "business_rule",
            "severity": "Error",
            "action": "FlagReview",
            "rule_config": {"preset": "ota_price_status", "status_column": "price_status", "price_column": "price"},
        },
    ]
