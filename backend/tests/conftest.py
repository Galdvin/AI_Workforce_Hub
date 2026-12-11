"""Shared pytest fixtures using an isolated temporary test database."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "tests" / "test_workforce_hub.db"
TEST_STORAGE = BACKEND_DIR / "tests" / "_test_storage"
TEST_LOGS = BACKEND_DIR / "tests" / "_test_logs"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["STORAGE_ROOT"] = str(TEST_STORAGE)
os.environ["LOG_DIR"] = str(TEST_LOGS)
os.environ["SECRET_KEY"] = "test-secret-key-for-automated-pytest-suite-only-0123456789abcdef"
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "TestAdmin@2026!"

import pytest
from fastapi.testclient import TestClient

from app.main import app, init_app_state


@pytest.fixture(scope="session")
def client() -> TestClient:
    init_app_state()
    with TestClient(app) as tc:
        yield tc
    for p in (TEST_DB,):
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
    for d in (TEST_STORAGE, TEST_LOGS):
        shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(scope="session")
def admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
