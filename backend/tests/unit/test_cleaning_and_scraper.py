"""Unit tests for deterministic cleaning, profiling, rules, duplicates, quality, error classification, and recovery."""
from __future__ import annotations

import pandas as pd

from app.agents.data_cleaning.deterministic import (
    clean_date_value,
    clean_numeric_value,
    clean_text_value,
    normalize_phone,
)
from app.agents.data_cleaning.duplicates import detect_duplicates
from app.agents.data_cleaning.profiler import detect_language_code, profile_dataframe
from app.agents.data_cleaning.quality import compute_quality_metrics
from app.agents.data_cleaning.rules import evaluate_rule, get_builtin_hotel_rules
from app.agents.scraper_monitoring.error_classifier import classify_error_text
from app.agents.scraper_monitoring.recovery import can_transition, evaluate_recovery_policy
from app.agents.scraper_monitoring.structure import compute_html_structure_fingerprint


def test_text_cleaning_preserves_meaningful_chars():
    val, changes = clean_text_value("  <b>Grand   Palace</b> &amp; Spa!!!  ")
    assert val == "Grand Palace & Spa!"
    assert "removed_html_tags" in changes
    assert "decoded_html_entities" in changes

    mojibake, _ = clean_text_value("CafÃ© Royal")
    assert mojibake == "Café Royal"

    null_val, nchanges = clean_text_value("N/A")
    assert null_val == ""
    assert "normalized_null_placeholder" in nchanges


def test_numeric_and_date_cleaning():
    n1 = clean_numeric_value("$1,250.50")
    assert n1["valid"] and n1["value"] == 1250.5 and n1["currency"] == "USD"

    n_neg = clean_numeric_value("-45.00", allow_negative=False)
    assert not n_neg["valid"]

    d_iso = clean_date_value("2026-12-20")
    assert d_iso["valid"] and d_iso["value"] == "2026-12-20"

    d_ambig = clean_date_value("05/06/2026")
    assert not d_ambig["valid"]

    phone, ok = normalize_phone("+91 98765-43210")
    assert ok and phone == "+919876543210"


def test_language_and_profiling():
    lang = detect_language_code("This is a wonderful luxury beachfront hotel in Mumbai.")
    assert lang == "en"

    df = pd.DataFrame([
        {"hotel_id": "H1", "hotel_name": "Grand Hotel", "price": "199.00"},
        {"hotel_id": "H2", "hotel_name": "N/A", "price": "250.00"},
    ])
    prof = profile_dataframe(df)
    assert prof["summary"]["total_records"] == 2
    assert "hotel_id" in prof["summary"]["candidate_primary_keys"]


def test_duplicate_detection_exact_and_fuzzy():
    rows = [
        {"hotel_name": "Grand Palace Hotel & Spa", "address": "12 Marine Drive, Colaba", "city": "Mumbai", "latitude": "18.9220", "longitude": "72.8347"},
        {"hotel_name": "grand palace hotel & spa", "address": "12 Marine Drive Colaba", "city": "Mumbai", "latitude": "18.9221", "longitude": "72.8348"},
        {"hotel_name": "Seaside Inn", "address": "100 Beach Rd", "city": "Goa", "latitude": "15.2993", "longitude": "74.1240"},
    ]
    groups = detect_duplicates(rows, key_columns=["hotel_name", "city"], similarity_threshold=80.0)
    assert len(groups) >= 1


def test_validation_rules_and_quality_scoring():
    hotel_rules = get_builtin_hotel_rules()
    seen: dict[str, set[str]] = {}
    bad_row = {
        "hotel_name": "",
        "latitude": "95.0",
        "longitude": "55.0",
        "star_rating": "7 Star",
        "price": "-10",
        "check_in": "2026-12-25",
        "check_out": "2026-12-22",
        "price_status": "Available",
    }
    issues = [res for r in hotel_rules if (res := evaluate_rule(r, bad_row, 0, seen)) is not None]
    assert len(issues) >= 5
    metrics = compute_quality_metrics(
        original_rows=[bad_row],
        cleaned_rows=[bad_row],
        validation_issues=issues,
        duplicate_row_count=0,
        format_issue_count=2,
    )
    assert not metrics["passed_threshold"]
    assert metrics["critical_failure_rows"] == 1


def test_scraper_error_classification_and_recovery_policies():
    cat1, sev1 = classify_error_text("ConnectTimeout: connection timed out after 30s")
    assert cat1 == "connection_timeout" and sev1 == "Medium"
    pol1 = evaluate_recovery_policy(cat1, attempt_number=1, retry_limit=3, restart_allowed=False)
    assert pol1["should_retry"] is True

    cat2, _ = classify_error_text("HTTP 401 Unauthorized: token expired")
    pol2 = evaluate_recovery_policy(cat2, attempt_number=1, retry_limit=3, restart_allowed=True)
    assert pol2["should_retry"] is False and pol2["next_status"] == "Authentication Required"

    cat3, _ = classify_error_text("Cloudflare Turnstile CAPTCHA detected")
    pol3 = evaluate_recovery_policy(cat3, attempt_number=1, retry_limit=3, restart_allowed=True)
    assert pol3["should_retry"] is False and pol3["manual_required"] is True

    assert can_transition("Scheduled", "Running")
    assert not can_transition("Disabled", "Running")


def test_html_structure_fingerprinting():
    html_a = "<html><body><div class='timestamp'>12:00</div><h1 class='hotel-title'>Taj</h1></body></html>"
    html_b = "<html><body><div class='timestamp'>13:45</div><h1 class='hotel-title'>Taj</h1></body></html>"
    fp_a = compute_html_structure_fingerprint(html_a, expected_selectors=["h1.hotel-title"])
    fp_b = compute_html_structure_fingerprint(html_b, expected_selectors=["h1.hotel-title"])
    assert fp_a["fingerprint"] == fp_b["fingerprint"]
    assert fp_a["structure_ok"] is True
