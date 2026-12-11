"""Reset uploaded files, generated exports, snapshots, and transactional DB job/scraper/audit records."""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
LOGS = ROOT / "logs"

TRANSACTIONAL_TABLES = [
    "CleaningExports",
    "CorrectionDictionary",
    "DuplicateGroupRecords",
    "DuplicateGroups",
    "DataReviewQueue",
    "DataQualityMetrics",
    "ValidationResults",
    "CleaningResults",
    "DataProfilingResults",
    "CleaningJobColumns",
    "CleaningJobs",
    "IncidentOccurrences",
    "ScraperIncidents",
    "ScraperRecoveryAttempts",
    "ScraperOutputMetrics",
    "ScraperLogs",
    "ScraperHealthMetrics",
    "ScraperHeartbeats",
    "ScraperExecutions",
    "ScraperSchedules",
    "ScraperConfigurations",
    "ScraperMaster",
    "AgentExecutions",
    "AgentEvents",
    "EventOutbox",
    "WebhookEvents",
    "WorkflowExecutions",
    "AIExecutionLogs",
    "AIUsageMetrics",
    "AIResponseCache",
    "NotificationHistory",
    "AuditLogs",
    "SystemHealthLogs",
]


def clear_dir_contents(directory: Path) -> int:
    removed = 0
    if not directory.exists():
        return removed
    for item in directory.iterdir():
        if item.name == ".gitkeep":
            continue
        try:
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def reset_dev_sqlite(db_path: Path) -> int | None:
    if not db_path.exists():
        return None
    conn = sqlite3.connect(str(db_path), timeout=15)
    try:
        for table in TRANSACTIONAL_TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute(
            "UPDATE AgentMaster SET ExecutionStatus='Idle', HealthStatus='Healthy', LastHeartbeatAt=NULL"
        )
        conn.commit()
        conn.execute("VACUUM")
    finally:
        conn.close()
    return db_path.stat().st_size


def main() -> None:
    u = clear_dir_contents(STORAGE / "uploads")
    e = clear_dir_contents(STORAGE / "exports")
    s = clear_dir_contents(STORAGE / "snapshots")
    l = clear_dir_contents(LOGS)
    db_size = reset_dev_sqlite(STORAGE / "ai_workforce_hub_dev.db")
    print(f"Cleared: uploads={u}, exports={e}, snapshots={s}, logs={l}")
    print(f"Dev DB size after reset & VACUUM: {db_size} bytes")


if __name__ == "__main__":
    main()
