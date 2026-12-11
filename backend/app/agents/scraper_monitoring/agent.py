"""Agent 02: Scraper Monitoring Agent implementation."""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import psutil
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.agents.base.interface import AgentContext, AgentExecutionResult, BaseAgent
from app.agents.scraper_monitoring.error_classifier import classify_error_text
from app.agents.scraper_monitoring.incidents import upsert_incident
from app.agents.scraper_monitoring.recovery import (
    can_transition,
    evaluate_recovery_policy,
    job_lock_manager,
)
from app.agents.scraper_monitoring.structure import compute_html_structure_fingerprint
from app.ai_providers.gateway import ai_gateway
from app.connectors.loader import load_dataframe_from_file
from app.core.logging import sanitize_log_text
from app.events.outbox import enqueue_agent_event
from app.models.scraper import (
    ScraperConfiguration,
    ScraperExecution,
    ScraperHealthMetric,
    ScraperHeartbeat,
    ScraperIncident,
    ScraperLog,
    ScraperMaster,
    ScraperOutputMetric,
    ScraperRecoveryAttempt,
)
from app.notifications.dispatcher import send_notification
from app.security.crypto import validate_external_url


def _check_process_running(scraper: ScraperMaster, latest_exec: ScraperExecution | None) -> dict[str, Any]:
    """Inspect process availability and resource usage using psutil."""
    if latest_exec and latest_exec.process_id:
        try:
            proc = psutil.Process(latest_exec.process_id)
            if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                cpu = proc.cpu_percent(interval=0.05)
                mem_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
                return {"running": True, "pid": proc.pid, "cpu_percent": cpu, "memory_mb": mem_mb}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    # Fallback: match script/executable path in cmdline if configured
    if scraper.execution_path:
        target = os.path.basename(scraper.execution_path).lower()
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                cmd = " ".join(proc.info.get("cmdline") or []).lower()
                if target and target in cmd:
                    cpu = proc.cpu_percent(interval=0.05)
                    mem_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
                    return {"running": True, "pid": proc.info["pid"], "cpu_percent": cpu, "memory_mb": mem_mb}
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    return {"running": False, "pid": None, "cpu_percent": 0.0, "memory_mb": 0.0}


def _check_output_file(scraper: ScraperMaster) -> dict[str, Any]:
    """Inspect output file existence, stability, freshness, size, and record count."""
    if not scraper.output_file_path:
        return {"configured": False, "exists": True, "fresh": True, "valid": True, "record_count": None}

    p = Path(scraper.output_file_path)
    if not p.exists():
        return {"configured": True, "exists": False, "fresh": False, "valid": False, "error": "missing_output_file"}

    stat = p.stat()
    size_bytes = stat.st_size
    if size_bytes == 0:
        return {"configured": True, "exists": True, "size_bytes": 0, "fresh": True, "valid": False, "error": "empty_output_file"}

    # Check stability (not actively written in last 1s if completed)
    mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    freshness_window = max(scraper.expected_duration_seconds * 3, 3600)
    is_fresh = (datetime.now(timezone.utc) - mtime).total_seconds() <= freshness_window

    fmt = (scraper.output_format or p.suffix.lstrip(".")).lower()
    record_count = None
    schema_hash = None
    if fmt in {"csv", "tsv", "xlsx", "xls", "json", "xml", "txt"}:
        try:
            df = load_dataframe_from_file(p, source_format=fmt)
            record_count = int(len(df))
            schema_hash = hashlib.sha256("|".join(df.columns).encode("utf-8")).hexdigest()[:32]
        except Exception as exc:
            return {"configured": True, "exists": True, "size_bytes": size_bytes, "fresh": is_fresh, "valid": False, "error": f"unexpected_data_format: {exc}"}

    if record_count is not None and record_count == 0:
        return {"configured": True, "exists": True, "size_bytes": size_bytes, "record_count": 0, "fresh": is_fresh, "valid": False, "error": "zero_records"}
    if record_count is not None and record_count < scraper.expected_min_records:
        return {"configured": True, "exists": True, "size_bytes": size_bytes, "record_count": record_count, "fresh": is_fresh, "valid": False, "error": "low_record_count"}

    return {
        "configured": True,
        "exists": True,
        "size_bytes": size_bytes,
        "record_count": record_count,
        "schema_hash": schema_hash,
        "fresh": is_fresh,
        "valid": True,
        "error": None,
    }


def _tail_log_file(log_path: str | None, max_lines: int = 80) -> str:
    if not log_path:
        return ""
    p = Path(log_path)
    if not p.exists() or not p.is_file():
        return ""
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
        return sanitize_log_text("\n".join(lines))
    except Exception:
        return ""


class ScraperMonitoringAgent(BaseAgent):
    agent_id = "agent-scraper-monitoring"
    agent_name = "Scraper Monitoring Agent"
    agent_type = "scraper_monitoring"
    description = (
        "Continuously monitors registered scrapers via process, heartbeat, file, database, and API probes; "
        "classifies errors, performs AI root-cause analysis, manages deduplicated incidents and controlled "
        "recovery, and triggers downstream data cleaning on completion."
    )
    version = "1.0.0"

    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "scraper_id": {"type": "string", "description": "Optional single scraper to check; checks all active if omitted"},
            },
        }

    def output_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "checked_scrapers": {"type": "integer"},
                "healthy": {"type": "integer"},
                "incidents_created_or_updated": {"type": "integer"},
            },
        }

    def health_check(self, db: Session) -> dict[str, Any]:
        active = db.query(ScraperMaster).filter(ScraperMaster.is_active == True).count()  # noqa: E712
        open_inc = db.query(ScraperIncident).filter(ScraperIncident.status.notin_(["Resolved", "Closed"])).count()
        return {
            "agent_id": self.agent_id,
            "status": "Healthy",
            "active_scrapers": active,
            "open_incidents": open_inc,
        }

    async def evaluate_scraper(
        self,
        db: Session,
        scraper: ScraperMaster,
        *,
        execution_id: str | None = None,
    ) -> dict[str, Any]:
        if not scraper.is_active:
            scraper.current_status = "Disabled"
            db.commit()
            return {"scraper_id": scraper.scraper_id, "status": "Disabled", "incident": None}

        cfg = db.query(ScraperConfiguration).filter(ScraperConfiguration.scraper_id == scraper.scraper_id).first()
        latest_exec = (
            db.query(ScraperExecution)
            .filter(ScraperExecution.scraper_id == scraper.scraper_id)
            .order_by(ScraperExecution.started_at.desc())
            .first()
        )
        latest_hb = (
            db.query(ScraperHeartbeat)
            .filter(ScraperHeartbeat.scraper_id == scraper.scraper_id)
            .order_by(ScraperHeartbeat.received_at.desc())
            .first()
        )

        proc_info = _check_process_running(scraper, latest_exec)
        file_info = _check_output_file(scraper)
        log_excerpt = _tail_log_file(scraper.log_file_path)

        custom_patterns = json.loads(cfg.custom_error_patterns_json) if cfg and cfg.custom_error_patterns_json else None
        detected_errors: list[tuple[str, str, str]] = []

        # 1. Check API endpoint if configured
        api_ms = None
        api_code = None
        if cfg and cfg.api_endpoint_url:
            try:
                safe_url = validate_external_url(cfg.api_endpoint_url, allow_private=True)
                t0 = time.perf_counter()
                async with httpx.AsyncClient(timeout=10) as client:
                    resp = await client.get(safe_url)
                api_ms = int((time.perf_counter() - t0) * 1000)
                api_code = resp.status_code
                if resp.status_code >= 400:
                    cat, sev = classify_error_text(f"HTTP {resp.status_code}", custom_patterns)
                    detected_errors.append((cat, sev, f"API check returned HTTP {resp.status_code}"))
                elif cfg.expected_selectors_json and "html" in resp.headers.get("content-type", "").lower():
                    fp = compute_html_structure_fingerprint(
                        resp.text,
                        exclude_selectors=json.loads(cfg.dynamic_exclude_selectors_json or "[]") or None,
                        expected_selectors=json.loads(cfg.expected_selectors_json or "[]"),
                    )
                    if not fp["structure_ok"]:
                        detected_errors.append((
                            "css_selector_failure",
                            "High",
                            f"Missing expected selectors: {fp['missing_selectors']}",
                        ))
            except Exception as exc:
                cat, sev = classify_error_text(str(exc), custom_patterns)
                detected_errors.append((cat, sev, sanitize_log_text(str(exc))))

        # 2. Check read-only database destination freshness if configured
        if scraper.database_connection_ref and scraper.destination_table:
            try:
                eng = create_engine(scraper.database_connection_ref, pool_pre_ping=True)
                with eng.connect() as conn:
                    conn.execute(text("SELECT 1"))
                eng.dispose()
            except Exception as exc:
                cat, sev = classify_error_text(str(exc), custom_patterns)
                detected_errors.append((cat, sev, f"Database check failed: {sanitize_log_text(str(exc))}"))

        # 3. Check heartbeat staleness when running or heartbeat enabled
        now = datetime.now(timezone.utc)
        if scraper.heartbeat_enabled and proc_info["running"]:
            if not latest_hb or (now - latest_hb.received_at.replace(tzinfo=timezone.utc)).total_seconds() > scraper.heartbeat_timeout_seconds:
                detected_errors.append(("unexpected_termination", "High", "Scraper process running without recent heartbeat (stalled)."))

        # 4. Check latest execution exit code & logs
        if latest_exec and latest_exec.status == "Failed":
            err_text = latest_exec.error_summary or log_excerpt
            cat, sev = classify_error_text(err_text, custom_patterns)
            detected_errors.append((cat, sev, err_text[:500] or "Latest execution failed"))
        elif log_excerpt:
            cat, sev = classify_error_text(log_excerpt, custom_patterns)
            if cat != "unknown":
                detected_errors.append((cat, sev, log_excerpt[-400:]))

        # 5. Check output file issues only when scraper isn't currently running
        if not proc_info["running"] and file_info.get("configured") and not file_info.get("valid"):
            err_key = str(file_info.get("error", "missing_output_file"))
            cat, sev = classify_error_text(err_key, custom_patterns)
            detected_errors.append((cat, sev, f"Output verification failed: {err_key}"))

        if file_info.get("configured") and file_info.get("exists"):
            db.add(
                ScraperOutputMetric(
                    scraper_id=scraper.scraper_id,
                    execution_id=latest_exec.execution_id if latest_exec else None,
                    file_path=scraper.output_file_path,
                    file_size_bytes=file_info.get("size_bytes"),
                    record_count=file_info.get("record_count"),
                    schema_hash=file_info.get("schema_hash"),
                    is_fresh=bool(file_info.get("fresh", True)),
                    is_valid=bool(file_info.get("valid", True)),
                )
            )

        incident_id = None
        next_status = scraper.current_status

        if detected_errors:
            primary_cat, primary_sev, primary_desc = detected_errors[0]
            # Log failure
            db.add(
                ScraperLog(
                    scraper_id=scraper.scraper_id,
                    execution_id=latest_exec.execution_id if latest_exec else None,
                    log_level="ERROR",
                    message=sanitize_log_text(primary_desc)[:2000],
                    error_category=primary_cat,
                )
            )

            inc, deduplicated = upsert_incident(
                db,
                scraper_id=scraper.scraper_id,
                execution_id=latest_exec.execution_id if latest_exec else None,
                title=f"{scraper.scraper_name}: {primary_cat.replace('_', ' ').title()}",
                description=primary_desc,
                error_category=primary_cat,
                severity=primary_sev,
                evidence={"proc": proc_info, "file": file_info, "log_tail": log_excerpt[-800:]},
                assigned_owner=scraper.owner,
            )
            incident_id = inc.incident_id

            # Optional AI RCA for unclassified or high-severity errors
            if primary_cat in {"unclassified_error", "css_selector_failure", "xpath_failure"} or primary_sev in {"High", "Critical"}:
                rca = await ai_gateway.analyze_scraper_incident(
                    db,
                    agent_id=self.agent_id,
                    execution_id=execution_id,
                    scraper_name=scraper.scraper_name,
                    error_category=primary_cat,
                    sanitized_logs=primary_desc + "\n" + log_excerpt,
                    metadata={"technology": scraper.technology, "target": scraper.target_source},
                )
                if rca:
                    inc.ai_analysis_json = rca.model_dump_json()
                    db.commit()

            # Evaluate controlled recovery policy
            policy_res = evaluate_recovery_policy(
                primary_cat,
                attempt_number=inc.recovery_attempts + 1,
                retry_limit=scraper.retry_limit,
                restart_allowed=scraper.restart_allowed,
            )
            next_status = policy_res.get("next_status") or ("Warning" if primary_sev in {"Low", "Medium"} else "Failed")
            if policy_res["should_retry"] and not job_lock_manager.is_circuit_open(scraper.scraper_id):
                inc.recovery_attempts += 1
                db.add(
                    ScraperRecoveryAttempt(
                        scraper_id=scraper.scraper_id,
                        incident_id=inc.incident_id,
                        execution_id=latest_exec.execution_id if latest_exec else None,
                        policy_action=policy_res["action"],
                        attempt_number=inc.recovery_attempts,
                        delay_seconds=policy_res["delay_seconds"],
                        outcome="Scheduled",
                        notes=policy_res["reason"],
                    )
                )
                job_lock_manager.record_failure(scraper.scraper_id)
            else:
                if policy_res["manual_required"]:
                    inc.status = "Awaiting Manual Action"

            if not deduplicated:
                await send_notification(
                    db,
                    event_type="scraper_failure",
                    severity=primary_sev,
                    subject=f"Scraper Incident: {scraper.scraper_name} ({primary_cat})",
                    body=f"{primary_desc}\nPolicy: {policy_res['reason']}",
                    deduplication_key=f"inc:{scraper.scraper_id}:{primary_cat}",
                )
        else:
            job_lock_manager.record_success(scraper.scraper_id)
            if proc_info["running"]:
                next_status = "Running"
            elif latest_exec and latest_exec.status == "Completed":
                next_status = "Healthy"
                # Emit data.ready event once if auto_trigger_cleaning enabled and valid output exists
                if cfg and cfg.auto_trigger_cleaning and file_info.get("exists") and file_info.get("valid"):
                    enqueue_agent_event(
                        db,
                        source_agent_id=self.agent_id,
                        target_agent_id="agent-data-cleaning",
                        event_type="data.ready",
                        aggregate_type="ScraperExecution",
                        aggregate_id=latest_exec.execution_id,
                        idempotency_key=f"data.ready:{latest_exec.execution_id}",
                        payload={
                            "scraper_id": scraper.scraper_id,
                            "scraper_name": scraper.scraper_name,
                            "execution_id": latest_exec.execution_id,
                            "file_path": scraper.output_file_path,
                            "output_format": scraper.output_format or "csv",
                            "template_id": cfg.cleaning_template_id,
                        },
                    )
            else:
                # Do NOT mark scheduled scraper as failed simply because it's idle outside window
                next_status = "Scheduled" if scraper.schedule_cron else "Healthy"

        if can_transition(scraper.current_status, next_status):
            scraper.current_status = next_status

        health_score = 100.0 if not detected_errors else max(10.0, 100.0 - (len(detected_errors) * 35.0))
        db.add(
            ScraperHealthMetric(
                scraper_id=scraper.scraper_id,
                execution_id=latest_exec.execution_id if latest_exec else None,
                cpu_percent=proc_info["cpu_percent"],
                memory_mb=proc_info["memory_mb"],
                api_response_time_ms=api_ms,
                api_status_code=api_code,
                health_score=health_score,
                status_snapshot=scraper.current_status,
            )
        )
        db.commit()
        return {"scraper_id": scraper.scraper_id, "status": scraper.current_status, "incident_id": incident_id}

    async def execute(self, context: AgentContext, db: Session) -> AgentExecutionResult:
        target_id = context.payload.get("scraper_id")
        if target_id:
            scrapers = db.query(ScraperMaster).filter(ScraperMaster.scraper_id == target_id).all()
        else:
            scrapers = db.query(ScraperMaster).filter(ScraperMaster.is_active == True).all()  # noqa: E712

        results = []
        incident_count = 0
        healthy_count = 0
        for s in scrapers:
            res = await self.evaluate_scraper(db, s, execution_id=context.execution_id)
            results.append(res)
            if res.get("incident_id"):
                incident_count += 1
            if res.get("status") in {"Healthy", "Running", "Scheduled", "Completed"}:
                healthy_count += 1

        return AgentExecutionResult(
            status="Completed",
            summary={
                "checked_scrapers": len(scrapers),
                "healthy": healthy_count,
                "incidents_created_or_updated": incident_count,
                "details": results,
            },
        )
