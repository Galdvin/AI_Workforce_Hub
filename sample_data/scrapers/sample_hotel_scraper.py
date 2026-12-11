"""Sample synthetic Hotel & OTA scraper demonstrating heartbeat reporting and failure simulation."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations" / "python"))
from awh_heartbeat import send_heartbeat  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scraper-id", default="sample-python-hotel")
    parser.add_argument("--output", default=str(ROOT / "storage" / "uploads" / "sample_scraped_hotels.csv"))
    parser.add_argument("--simulate-failure", choices=["none", "timeout", "http_401", "captcha"], default="none")
    args = parser.parse_args()

    if args.simulate_failure == "timeout":
        send_heartbeat(args.scraper_id, status="Failed", error_summary="ConnectTimeout: timed out after 30s")
        print("ERROR: ConnectTimeout: connection timed out while fetching OTA rates", file=sys.stderr)
        return 1
    if args.simulate_failure == "http_401":
        send_heartbeat(args.scraper_id, status="Failed", error_summary="HTTP 401 Unauthorized: API token expired")
        print("ERROR: HTTP 401 Unauthorized", file=sys.stderr)
        return 2
    if args.simulate_failure == "captcha":
        send_heartbeat(args.scraper_id, status="Failed", error_summary="CAPTCHA challenge detected: verify you are human")
        print("ERROR: Cloudflare Turnstile / CAPTCHA detected", file=sys.stderr)
        return 3

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"hotel_name": "Grand   Palace & Spa", "city": "Mumbai", "latitude": "18.9220", "longitude": "72.8347", "star_rating": "5 Star", "price": "$199.50", "price_status": "Available", "check_in": "2026-12-20", "check_out": "2026-12-22"},
        {"hotel_name": "<b>Seaside</b> Resort", "city": "Goa", "latitude": "15.2993", "longitude": "74.1240", "star_rating": "4 Star", "price": "145.00", "price_status": "Available", "check_in": "2026-12-20", "check_out": "2026-12-23"},
    ]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    send_heartbeat(args.scraper_id, status="Completed", processed=len(rows), success=len(rows), stage="finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
