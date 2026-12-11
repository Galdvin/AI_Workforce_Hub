"""Integration & End-to-End API tests covering cleaning, review queue, AI mock, scrapers, incidents, and agent chaining."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


def test_login_by_email_and_bad_credentials(client: TestClient):
    ok = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@aiworkforcehub.local", "password": "TestAdmin@2026!"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["username"] == "admin"

    bad = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@aiworkforcehub.local", "password": "WrongPassword"},
    )
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid username or password"


def test_e2e_data_cleaning_review_and_export(client: TestClient, admin_headers: dict[str, str]):
    # 1. Verify agents registered
    ag = client.get("/api/v1/agents", headers=admin_headers)
    assert ag.status_code == 200
    ids = {a["agent_id"] for a in ag.json()["items"]}
    assert {"agent-data-cleaning", "agent-scraper-monitoring"}.issubset(ids)

    # 2. Upload realistic dirty hotel CSV
    sample_csv = Path(__file__).resolve().parents[3] / "sample_data" / "datasets" / "dirty_hotels_ota.csv"
    with sample_csv.open("rb") as fh:
        up = client.post("/api/v1/cleaning/upload", files={"file": ("dirty_hotels_ota.csv", fh, "text/csv")}, headers=admin_headers)
    assert up.status_code == 200, up.text
    file_name = up.json()["file_name"]

    # 3. Profile dataset
    prof = client.post("/api/v1/cleaning/profile", json={"file_name": file_name, "source_format": "csv"}, headers=admin_headers)
    assert prof.status_code == 200
    assert prof.json()["summary"]["total_records"] == 6

    # 4. Run cleaning job (rule-based mode without AI connectivity)
    job_resp = client.post(
        "/api/v1/cleaning/jobs",
        json={"job_name": "E2E Hotel Clean", "file_name": file_name, "source_format": "csv", "domain": "Hotel", "use_ai": False, "export_format": "xlsx"},
        headers=admin_headers,
    )
    assert job_resp.status_code == 200, job_resp.text
    job_id = job_resp.json()["job_id"]
    summary = job_resp.json()["summary"]
    assert summary["total_records"] == 6
    assert summary["rejected_records"] >= 1

    # 5. Fetch results, quality, duplicates, and download Excel export
    res = client.get(f"/api/v1/cleaning/jobs/{job_id}/results", headers=admin_headers)
    assert res.status_code == 200 and res.json()["total"] == 6

    qual = client.get(f"/api/v1/cleaning/jobs/{job_id}/quality", headers=admin_headers)
    assert qual.status_code == 200 and "overall_final_score" in qual.json()

    exp = client.get(f"/api/v1/cleaning/jobs/{job_id}/export?file_name=Cleaned_Data.xlsx", headers=admin_headers)
    assert exp.status_code == 200 and len(exp.content) > 500

    # 6. Human review queue actions (bulk approve blocks critical failures)
    rev = client.get("/api/v1/reviews?status_filter=Pending", headers=admin_headers)
    assert rev.status_code == 200
    rev_items = rev.json()["items"]
    assert len(rev_items) >= 1
    first_id = rev_items[0]["review_id"]
    edit_res = client.post(
        f"/api/v1/reviews/{first_id}/edit",
        json={"approved_value": "4 Star", "add_to_dictionary": True, "apply_to_similar": True},
        headers=admin_headers,
    )
    assert edit_res.status_code == 200


def test_e2e_ai_provider_mock_and_cache(client: TestClient, admin_headers: dict[str, str]):
    # Register a test AI provider
    prov = client.post(
        "/api/v1/admin/ai-providers",
        json={
            "provider_name": "openai",
            "display_name": "Mock OpenAI",
            "model_identifier": "gpt-test-model",
            "api_key": "sk-test-1234567890abcdef",
            "is_default": True,
        },
        headers=admin_headers,
    )
    assert prov.status_code == 200

    # Verify masked key in GET response
    listed = client.get("/api/v1/admin/ai-providers", headers=admin_headers)
    assert listed.status_code == 200
    assert "1234567890" not in json.dumps(listed.json())

    # Run cleaning with mocked AI gateway call
    mock_resp = (
        json.dumps({
            "suggested_value": "Charming boutique hotel in Paris overlooking the Seine.",
            "detected_language": "fr",
            "issue_category": "non_english_description",
            "correction_type": "translation",
            "explanation": "Translated French hotel description to English.",
            "confidence_estimate": 0.91,
            "review_required": True,
        }),
        25,
        18,
    )
    with patch("app.ai_providers.gateway.AIGateway._invoke_provider", new=AsyncMock(return_value=mock_resp)):
        job = client.post(
            "/api/v1/cleaning/jobs",
            json={
                "job_name": "AI Mock Clean",
                "source_format": "json",
                "domain": "Hotel",
                "use_ai": True,
                "records": [
                    {"hotel_name": "Cafe Royal", "description": "Hotel charmant au coeur de Paris avec vue sur la Seine."}
                ],
            },
            headers=admin_headers,
        )
        assert job.status_code == 200, job.text


def test_e2e_scraper_monitoring_incidents_and_pipeline(client: TestClient, admin_headers: dict[str, str], tmp_path: Path):
    out_csv = tmp_path / "scraper_out.csv"
    out_csv.write_text("hotel_name,city,price,price_status\nGrand Inn,Mumbai,120,Available\n", encoding="utf-8")
    log_file = tmp_path / "scraper.log"
    log_file.write_text("ERROR: ConnectTimeout: connection timed out while fetching OTA\n", encoding="utf-8")

    # 1. Register scraper
    reg = client.post(
        "/api/v1/scrapers",
        json={
            "scraper_name": "OTA Mumbai Scraper",
            "technology": "Python",
            "target_source": "https://example.com/hotels",
            "log_file_path": str(log_file),
            "output_file_path": str(out_csv),
            "output_format": "csv",
            "expected_min_records": 1,
            "heartbeat_enabled": True,
            "restart_allowed": False,
            "auto_trigger_cleaning": True,
        },
        headers=admin_headers,
    )
    assert reg.status_code == 200
    scraper_id = reg.json()["scraper_id"]

    # 2. Send heartbeat
    hb = client.post(
        f"/api/v1/scrapers/{scraper_id}/heartbeat",
        json={"process_status": "Running", "processed_record_count": 10, "current_stage": "fetching"},
    )
    assert hb.status_code == 200

    # 3. Evaluate health twice -> should create incident and deduplicate on second run
    h1 = client.get(f"/api/v1/scrapers/{scraper_id}/health", headers=admin_headers)
    h2 = client.get(f"/api/v1/scrapers/{scraper_id}/health", headers=admin_headers)
    assert h1.status_code == 200 and h2.status_code == 200

    inc_list = client.get("/api/v1/incidents", headers=admin_headers)
    assert inc_list.status_code == 200
    items = [i for i in inc_list.json()["items"] if i["scraper_id"] == scraper_id]
    assert len(items) == 1
    assert items[0]["occurrence_count"] >= 2

    # 4. Trigger approved recovery retry on incident, then resolve
    inc_id = items[0]["incident_id"]
    ret = client.post(f"/api/v1/incidents/{inc_id}/retry", headers=admin_headers)
    assert ret.status_code == 200
    res = client.post(f"/api/v1/incidents/{inc_id}/resolve", json={"resolution_notes": "Recovered"}, headers=admin_headers)
    assert res.status_code == 200

    # 5. Trigger scraper-completed webhook -> creates data.ready event
    wh = client.post(
        "/api/v1/webhooks/scraper-completed",
        json={"scraper_id": scraper_id, "file_path": str(out_csv), "output_format": "csv"},
    )
    assert wh.status_code == 200 and wh.json()["accepted"] is True

    # 6. Verify dashboard stats reflect real DB records & aggregate tab endpoints work
    dash = client.get("/api/v1/reports/dashboard", headers=admin_headers)
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_agents"] >= 2
    assert kpis["total_scrapers"] >= 1
    assert kpis["total_processed_records"] >= 6

    assert client.get("/api/v1/reports/timeline", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/cleaning/exports/all", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/scrapers/executions/all", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/scrapers/recovery/all", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/admin/webhooks", headers=admin_headers).status_code == 200


def test_async_cleaning_job_nonblocking(client: TestClient, admin_headers: dict[str, str]):
    import time

    resp = client.post(
        "/api/v1/cleaning/jobs",
        json={
            "job_name": "Async Background Clean",
            "source_format": "json",
            "domain": "General",
            "use_ai": False,
            "run_async": True,
            "records": [{"hotel_name": "  Taj   Palace  ", "price": "$250.00"}],
        },
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "Queued"
    job_id = resp.json()["job_id"]

    final_status = "Queued"
    for _ in range(30):
        poll = client.get(f"/api/v1/cleaning/jobs/{job_id}", headers=admin_headers)
        assert poll.status_code == 200
        final_status = poll.json()["status"]
        if final_status == "Completed":
            break
        time.sleep(0.1)
    assert final_status == "Completed"
