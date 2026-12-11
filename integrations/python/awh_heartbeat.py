"""Lightweight non-blocking Heartbeat client for Python scrapers."""
from __future__ import annotations

import os
from typing import Optional
import httpx


def send_heartbeat(
    scraper_id: str,
    *,
    base_url: str | None = None,
    execution_id: Optional[str] = None,
    status: str = "Running",
    processed: int = 0,
    success: int = 0,
    failures: int = 0,
    stage: str = "extracting",
    error_summary: Optional[str] = None,
) -> bool:
    """Send a heartbeat signal to AI Workforce Hub without crashing the scraper on network issues."""
    target = (base_url or os.environ.get("AWH_BASE_URL", "http://127.0.0.1:8000")).rstrip("/")
    try:
        resp = httpx.post(
            f"{target}/api/v1/scrapers/{scraper_id}/heartbeat",
            json={
                "execution_id": execution_id,
                "process_status": status,
                "processed_record_count": processed,
                "success_count": success,
                "failure_count": failures,
                "current_stage": stage,
                "error_summary": error_summary,
            },
            timeout=5.0,
        )
        return resp.status_code < 400
    except Exception:
        return False
