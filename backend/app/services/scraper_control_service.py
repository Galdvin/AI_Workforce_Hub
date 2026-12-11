"""Allowlisted local scraper execution, termination, and live log reading."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import psutil
from sqlalchemy.orm import Session

from app.agents.scraper_monitoring.recovery import job_lock_manager
from app.core.logging import sanitize_log_text
from app.models.scraper import ScraperExecution, ScraperLog, ScraperMaster


def start_approved_scraper(db: Session, scraper: ScraperMaster, triggered_by: str) -> ScraperExecution:
    """Start an administrator-approved scraper without shell=True."""
    if not scraper.executable_path or not scraper.execution_path:
        raise ValueError("Scraper executable_path and execution_path must be configured and approved.")
    if not job_lock_manager.acquire(scraper.scraper_id):
        raise RuntimeError("Scraper execution lock already held (duplicate run prevented).")

    try:
        args = json.loads(scraper.approved_arguments_json) if scraper.approved_arguments_json else []
        if not isinstance(args, list):
            raise ValueError("Approved arguments must be a JSON string array.")
        cmd = [scraper.executable_path, scraper.execution_path, *[str(a) for a in args]]
        cwd = scraper.working_directory if scraper.working_directory and Path(scraper.working_directory).exists() else None

        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        exec_row = ScraperExecution(
            scraper_id=scraper.scraper_id,
            process_id=proc.pid,
            trigger_type="manual",
            status="Running",
            started_at=datetime.now(timezone.utc),
        )
        scraper.current_status = "Running"
        db.add(exec_row)
        db.add(
            ScraperLog(
                scraper_id=scraper.scraper_id,
                execution_id=exec_row.execution_id,
                log_level="INFO",
                message=f"Started approved scraper process PID={proc.pid} by {triggered_by}",
            )
        )
        db.commit()
        return exec_row
    finally:
        job_lock_manager.release(scraper.scraper_id)


def stop_approved_scraper(db: Session, scraper: ScraperMaster, stopped_by: str) -> bool:
    latest = (
        db.query(ScraperExecution)
        .filter(ScraperExecution.scraper_id == scraper.scraper_id, ScraperExecution.status == "Running")
        .order_by(ScraperExecution.started_at.desc())
        .first()
    )
    stopped = False
    if latest and latest.process_id:
        try:
            proc = psutil.Process(latest.process_id)
            proc.terminate()
            proc.wait(timeout=5)
            stopped = True
        except psutil.TimeoutExpired:
            proc.kill()
            stopped = True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        latest.status = "Paused"
        latest.completed_at = datetime.now(timezone.utc)

    scraper.current_status = "Paused"
    db.add(
        ScraperLog(
            scraper_id=scraper.scraper_id,
            execution_id=latest.execution_id if latest else None,
            log_level="WARNING",
            message=f"Scraper stopped by {stopped_by} (process_terminated={stopped})",
        )
    )
    db.commit()
    return stopped


def read_scraper_logs(db: Session, scraper: ScraperMaster, limit: int = 100) -> list[dict]:
    db_logs = (
        db.query(ScraperLog)
        .filter(ScraperLog.scraper_id == scraper.scraper_id)
        .order_by(ScraperLog.logged_at.desc())
        .limit(limit)
        .all()
    )
    items = [
        {
            "log_id": l.log_id,
            "level": l.log_level,
            "message": sanitize_log_text(l.message),
            "error_category": l.error_category,
            "logged_at": l.logged_at.isoformat(),
            "source": "database",
        }
        for l in db_logs
    ]
    if scraper.log_file_path and os.path.exists(scraper.log_file_path):
        try:
            lines = Path(scraper.log_file_path).read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
            for line in reversed(lines):
                items.append({
                    "log_id": None,
                    "level": "FILE",
                    "message": sanitize_log_text(line),
                    "error_category": None,
                    "logged_at": datetime.now(timezone.utc).isoformat(),
                    "source": "log_file",
                })
        except Exception:
            pass
    return items[:limit]
