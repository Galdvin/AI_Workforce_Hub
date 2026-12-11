"""Security tests: auth, RBAC escalation, path traversal, SSRF, XXE, formula injection, credential masking."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.connectors.loader import ConnectorError, load_dataframe_from_file
from app.core.config import get_settings
from app.security.crypto import ensure_safe_path, sanitize_spreadsheet_cell, validate_external_url


def test_unauthorized_access_blocked(client: TestClient):
    assert client.get("/api/v1/agents").status_code == 401
    assert client.get("/api/v1/cleaning/jobs").status_code == 401
    assert client.get("/api/v1/scrapers").status_code == 401
    assert client.get("/api/v1/admin/audit-logs").status_code == 401


def test_rbac_permission_escalation_blocked(client: TestClient, admin_headers: dict[str, str]):
    # Create a Read-only User
    client.post(
        "/api/v1/admin/users",
        json={
            "username": "readonly_tester",
            "email": "ro@example.com",
            "full_name": "Read Only",
            "password": "ReadOnly@2026!",
            "roles": ["Read-only User"],
        },
        headers=admin_headers,
    )
    login = client.post("/api/v1/auth/login", json={"username": "readonly_tester", "password": "ReadOnly@2026!"})
    assert login.status_code == 200
    ro_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Read allowed
    assert client.get("/api/v1/agents", headers=ro_headers).status_code == 200
    # Write/Admin blocked with 403
    assert client.post("/api/v1/validation/rules", json={"rule_name": "X", "rule_type": "mandatory"}, headers=ro_headers).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", headers=ro_headers).status_code == 403
    assert client.get("/api/v1/admin/ai-providers", headers=ro_headers).status_code == 403


def test_invalid_file_upload_rejected(client: TestClient, admin_headers: dict[str, str]):
    resp = client.post(
        "/api/v1/cleaning/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=admin_headers,
    )
    assert resp.status_code == 400


def test_path_traversal_blocked():
    base = get_settings().storage_path / "uploads"
    with pytest.raises(PermissionError):
        ensure_safe_path(base, "../../etc/passwd")


def test_ssrf_private_hosts_blocked():
    for bad_url in [
        "http://127.0.0.1:8000/admin",
        "http://localhost:5678",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "file:///etc/passwd",
    ]:
        with pytest.raises(ValueError):
            validate_external_url(bad_url, allow_private=False)


def test_xxe_attack_blocked(tmp_path: Path):
    xxe_file = tmp_path / "xxe.xml"
    xxe_file.write_text(
        '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><root><row><name>&xxe;</name></row></root>',
        encoding="utf-8",
    )
    with pytest.raises(Exception):
        load_dataframe_from_file(xxe_file, source_format="xml")


def test_spreadsheet_formula_injection_neutralized():
    assert sanitize_spreadsheet_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_spreadsheet_cell("+1+1").startswith("'")
    assert sanitize_spreadsheet_cell("@SUM(A1:A2)").startswith("'")
    assert sanitize_spreadsheet_cell("Grand Palace") == "Grand Palace"
