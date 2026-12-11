"""Authorized Remote Scraper Monitoring Worker (pushes local host process/file telemetry)."""
from __future__ import annotations

import argparse
import os
import time
import httpx
import psutil


def report_health(base_url: str, scraper_id: str, output_file: str | None = None) -> None:
    count = 0
    if output_file and os.path.exists(output_file):
        with open(output_file, "r", encoding="utf-8", errors="replace") as fh:
            count = max(sum(1 for _ in fh) - 1, 0)
    cpu = psutil.cpu_percent(interval=0.2)
    httpx.post(
        f"{base_url.rstrip('/')}/api/v1/scrapers/{scraper_id}/heartbeat",
        json={
            "process_status": "Running",
            "processed_record_count": count,
            "current_stage": f"remote_worker_cpu_{cpu}",
        },
        timeout=5.0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--scraper-id", required=True)
    parser.add_argument("--output-file", default=None)
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    while True:
        try:
            report_health(args.base_url, args.scraper_id, args.output_file)
        except Exception:
            pass
        time.sleep(args.interval)
