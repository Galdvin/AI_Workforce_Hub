"""Data Cleaning Agent API endpoints: upload, profile, jobs, results, quality, duplicates, export, sources."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.base.interface import TriggerMode
from app.agents.base.registry import agent_registry
from app.agents.data_cleaning.profiler import profile_dataframe
from app.connectors.loader import (
    list_excel_sheets,
    load_dataframe_from_file,
    load_from_rest_api,
    test_sql_server_connection,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.models.cleaning import (
    CleaningExport,
    CleaningJob,
    CleaningResult,
    CleaningTemplate,
    CorrectionDictionary,
    DataProfilingResult,
    DataQualityMetric,
    DataSourceConfiguration,
    DataSourceMaster,
    DuplicateGroup,
    DuplicateGroupRecord,
    ValidationResult,
)
from app.models.core import User
from app.security.crypto import encrypt_secret, ensure_safe_path
from app.security.rbac import require_permission
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/cleaning", tags=["Data Cleaning"])


class ProfileRequest(BaseModel):
    file_name: str
    source_format: str | None = None
    sheet_name: str | None = None
    selected_columns: list[str] | None = None


class CreateCleaningJobRequest(BaseModel):
    job_name: str
    file_name: str | None = None
    source_format: str = "csv"
    template_id: str | None = None
    domain: str = "Hotel"
    sheet_name: str | None = None
    selected_columns: list[str] | None = None
    use_ai: bool = True
    export_format: str = "xlsx"
    quality_threshold: float = 95.0
    run_async: bool = False
    records: list[dict[str, Any]] | None = None


class CreateDataSourceRequest(BaseModel):
    source_name: str
    source_type: str
    description: str | None = None
    is_read_only: bool = True
    connection_config: dict[str, Any] = {}


class DictionaryEntryRequest(BaseModel):
    domain: str = "General"
    column_name: str | None = None
    original_pattern: str
    approved_replacement: str
    is_case_sensitive: bool = False


def _run_cleaning_job_thread(job_id: str, username: str, payload: dict[str, Any]) -> None:
    import asyncio

    async def _runner() -> None:
        db = SessionLocal()
        try:
            await agent_registry.execute_agent(
                "agent-data-cleaning",
                db,
                trigger_mode=TriggerMode.API,
                triggered_by=username,
                payload={"job_id": job_id, **payload},
            )
        finally:
            db.close()

    asyncio.run(_runner())


def _run_cleaning_job_bg(job_id: str, username: str, payload: dict[str, Any]) -> None:
    import threading

    t = threading.Thread(
        target=_run_cleaning_job_thread,
        args=(job_id, username, payload),
        daemon=True,
    )
    t.start()


@router.post("/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    user: User = Depends(require_permission("cleaning:write")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")

    clean_name = Path(file.filename).name
    ext = Path(clean_name).suffix.lower()
    if ext not in settings.allowed_extensions_set:
        raise HTTPException(status_code=400, detail=f"File extension '{ext}' is not allowed.")

    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_size_mb}MB limit.")

    uploads_dir = settings.storage_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:12]}_{clean_name}"
    dest = ensure_safe_path(uploads_dir, stored_name)
    dest.write_bytes(content)

    sheets = list_excel_sheets(dest) if ext in {".xlsx", ".xls"} else []
    df_preview = load_dataframe_from_file(dest, max_rows=20)
    record_audit_event(
        db,
        action="cleaning.upload",
        resource_type="UploadFile",
        resource_id=stored_name,
        user_id=user.user_id,
        username=user.username,
        details={"original_name": clean_name, "bytes": len(content)},
    )
    return {
        "file_name": stored_name,
        "original_name": clean_name,
        "source_format": ext.lstrip("."),
        "size_bytes": len(content),
        "sheets": sheets,
        "columns": list(df_preview.columns),
        "preview_rows": df_preview.head(10).to_dict(orient="records"),
    }


@router.post("/profile")
def profile_dataset(
    body: ProfileRequest,
    _user: User = Depends(require_permission("cleaning:read")),
):
    settings = get_settings()
    path = ensure_safe_path(settings.storage_path / "uploads", body.file_name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Uploaded file not found")
    df = load_dataframe_from_file(
        path,
        source_format=body.source_format,
        sheet_name=body.sheet_name,
        selected_columns=body.selected_columns,
    )
    return profile_dataframe(df)


@router.post("/jobs")
async def create_cleaning_job(
    body: CreateCleaningJobRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cleaning:write")),
):
    settings = get_settings()
    file_path = None
    if body.file_name:
        resolved = ensure_safe_path(settings.storage_path / "uploads", body.file_name)
        if not resolved.exists():
            raise HTTPException(status_code=404, detail="Uploaded file not found")
        file_path = str(resolved)

    cfg = {
        "domain": body.domain,
        "sheet_name": body.sheet_name,
        "selected_columns": body.selected_columns,
        "use_ai": body.use_ai,
        "export_format": body.export_format,
        "quality_threshold": body.quality_threshold,
    }
    if body.records is not None:
        cfg["records"] = body.records

    job = CleaningJob(
        job_id=str(uuid.uuid4()),
        job_name=body.job_name,
        template_id=body.template_id,
        source_file_name=body.file_name,
        source_file_path=file_path,
        source_format=body.source_format,
        status="Queued",
        config_json=json.dumps(cfg),
        created_by=user.username,
    )
    db.add(job)
    db.commit()

    record_audit_event(
        db,
        action="cleaning.job_created",
        resource_type="CleaningJob",
        resource_id=job.job_id,
        user_id=user.user_id,
        username=user.username,
        details={"job_name": job.job_name, "domain": body.domain},
    )

    if body.run_async:
        background_tasks.add_task(_run_cleaning_job_bg, job.job_id, user.username, cfg)
        return {"job_id": job.job_id, "status": "Queued"}

    exec_row, result = await agent_registry.execute_agent(
        "agent-data-cleaning",
        db,
        trigger_mode=TriggerMode.API,
        triggered_by=user.username,
        payload={"job_id": job.job_id, **cfg},
    )
    db.refresh(job)
    return {
        "job_id": job.job_id,
        "execution_id": exec_row.execution_id,
        "status": job.status,
        "summary": result.summary,
    }


@router.get("/jobs")
def list_cleaning_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("cleaning:read")),
):
    q = db.query(CleaningJob)
    if status_filter:
        q = q.filter(CleaningJob.status == status_filter)
    total = q.count()
    rows = q.order_by(CleaningJob.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "job_id": j.job_id,
                "job_name": j.job_name,
                "source_file_name": j.source_file_name,
                "source_format": j.source_format,
                "status": j.status,
                "total_records": j.total_records,
                "processed_records": j.processed_records,
                "corrected_records": j.corrected_records,
                "rejected_records": j.rejected_records,
                "review_required_records": j.review_required_records,
                "duplicate_records": j.duplicate_records,
                "original_quality_score": j.original_quality_score,
                "final_quality_score": j.final_quality_score,
                "created_by": j.created_by,
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/jobs/{job_id}")
def get_cleaning_job(job_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    job = db.query(CleaningJob).filter(CleaningJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Cleaning job not found")
    prof = db.query(DataProfilingResult).filter(DataProfilingResult.job_id == job_id).first()
    exports = db.query(CleaningExport).filter(CleaningExport.job_id == job_id).all()
    return {
        "job_id": job.job_id,
        "job_name": job.job_name,
        "source_file_name": job.source_file_name,
        "source_format": job.source_format,
        "status": job.status,
        "total_records": job.total_records,
        "processed_records": job.processed_records,
        "corrected_records": job.corrected_records,
        "rejected_records": job.rejected_records,
        "review_required_records": job.review_required_records,
        "duplicate_records": job.duplicate_records,
        "original_quality_score": job.original_quality_score,
        "final_quality_score": job.final_quality_score,
        "profiling": {
            "summary": json.loads(prof.summary_json),
            "column_profiles": json.loads(prof.column_profiles_json),
            "language_distribution": json.loads(prof.language_distribution_json or "{}"),
            "anomalies": json.loads(prof.anomalies_json or "[]"),
        }
        if prof
        else None,
        "exports": [
            {"export_id": e.export_id, "file_name": e.file_name, "export_type": e.export_type, "record_count": e.record_count}
            for e in exports
        ],
    }


@router.post("/jobs/{job_id}/cancel")
def cancel_cleaning_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("cleaning:write"))):
    job = db.query(CleaningJob).filter(CleaningJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = "Cancelled"
    db.commit()
    record_audit_event(db, action="cleaning.job_cancelled", resource_type="CleaningJob", resource_id=job_id, user_id=user.user_id, username=user.username)
    return {"job_id": job_id, "status": "Cancelled"}


@router.post("/jobs/{job_id}/retry")
async def retry_cleaning_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("cleaning:write"))):
    job = db.query(CleaningJob).filter(CleaningJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    cfg = json.loads(job.config_json or "{}")
    exec_row, result = await agent_registry.execute_agent(
        "agent-data-cleaning",
        db,
        trigger_mode=TriggerMode.MANUAL,
        triggered_by=user.username,
        payload={"job_id": job.job_id, **cfg},
    )
    return {"job_id": job.job_id, "execution_id": exec_row.execution_id, "summary": result.summary}


@router.get("/jobs/{job_id}/results")
def get_cleaning_results(
    job_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("cleaning:read")),
):
    q = db.query(CleaningResult).filter(CleaningResult.job_id == job_id)
    if status_filter:
        q = q.filter(CleaningResult.record_status == status_filter)
    total = q.count()
    rows = q.order_by(CleaningResult.row_index.asc()).offset((page - 1) * page_size).limit(page_size).all()
    val_issues = db.query(ValidationResult).filter(ValidationResult.job_id == job_id).all()
    issues_by_row: dict[int, list[dict]] = {}
    for vi in val_issues:
        issues_by_row.setdefault(vi.row_index, []).append({
            "column_name": vi.column_name,
            "severity": vi.severity,
            "action_taken": vi.action_taken,
            "message": vi.message,
        })
    return {
        "items": [
            {
                "result_id": r.result_id,
                "row_index": r.row_index,
                "original_row": json.loads(r.original_row_json),
                "cleaned_row": json.loads(r.cleaned_row_json),
                "changes": json.loads(r.changes_json or "{}"),
                "record_status": r.record_status,
                "record_quality_score": r.record_quality_score,
                "has_critical_failure": r.has_critical_failure,
                "validation_issues": issues_by_row.get(r.row_index, []),
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/jobs/{job_id}/quality")
def get_cleaning_quality(job_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    m = db.query(DataQualityMetric).filter(DataQualityMetric.job_id == job_id).order_by(DataQualityMetric.created_at.desc()).first()
    if not m:
        raise HTTPException(status_code=404, detail="Quality metrics not found")
    return {
        "completeness_score": m.completeness_score,
        "validity_score": m.validity_score,
        "consistency_score": m.consistency_score,
        "uniqueness_score": m.uniqueness_score,
        "language_format_score": m.language_format_score,
        "overall_original_score": m.overall_original_score,
        "overall_final_score": m.overall_final_score,
        "passed_threshold": m.passed_threshold,
        "column_metrics": json.loads(m.column_metrics_json or "{}"),
    }


@router.get("/jobs/{job_id}/duplicates")
def get_job_duplicates(job_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    groups = db.query(DuplicateGroup).filter(DuplicateGroup.job_id == job_id).all()
    out = []
    for g in groups:
        recs = db.query(DuplicateGroupRecord).filter(DuplicateGroupRecord.group_id == g.group_id).all()
        out.append({
            "group_id": g.group_id,
            "match_type": g.match_type,
            "similarity_score": g.similarity_score,
            "match_keys": json.loads(g.match_keys_json or "[]"),
            "resolution_status": g.resolution_status,
            "records": [
                {"row_index": rec.row_index, "is_primary": rec.is_primary, "data": json.loads(rec.record_snapshot_json)}
                for rec in recs
            ],
        })
    return {"items": out, "total": len(out)}


@router.get("/jobs/{job_id}/export")
def download_job_export(
    job_id: str,
    file_name: str = Query("Cleaned_Data.xlsx"),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("cleaning:export")),
):
    exp = (
        db.query(CleaningExport)
        .filter(CleaningExport.job_id == job_id, CleaningExport.file_name == file_name)
        .first()
    )
    if not exp or not Path(exp.file_path).exists():
        raise HTTPException(status_code=404, detail="Export file not found")
    return FileResponse(path=exp.file_path, filename=exp.file_name)


@router.get("/exports/all")
def list_all_exports(
    limit: int = Query(100, ge=1, le=300),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("cleaning:read")),
):
    rows = db.query(CleaningExport).order_by(CleaningExport.created_at.desc()).limit(limit).all()
    jobs = {j.job_id: j.job_name for j in db.query(CleaningJob).all()}
    return {
        "items": [
            {
                "export_id": e.export_id,
                "job_id": e.job_id,
                "job_name": jobs.get(e.job_id, e.job_id),
                "export_type": e.export_type,
                "file_name": e.file_name,
                "record_count": e.record_count,
                "exported_by": e.exported_by,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.get("/templates")
def list_templates(db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    rows = db.query(CleaningTemplate).filter(CleaningTemplate.is_active == True).all()  # noqa: E712
    return {
        "items": [
            {
                "template_id": t.template_id,
                "template_name": t.template_name,
                "domain": t.domain,
                "description": t.description,
                "config": json.loads(t.config_json),
                "is_built_in": t.is_built_in,
            }
            for t in rows
        ]
    }


@router.get("/sources")
def list_data_sources(db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    rows = db.query(DataSourceMaster).all()
    return {
        "items": [
            {
                "data_source_id": s.data_source_id,
                "source_name": s.source_name,
                "source_type": s.source_type,
                "description": s.description,
                "is_read_only": s.is_read_only,
                "is_active": s.is_active,
            }
            for s in rows
        ]
    }


@router.post("/sources")
def create_data_source(
    body: CreateDataSourceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cleaning:write")),
):
    src = DataSourceMaster(
        source_name=body.source_name,
        source_type=body.source_type,
        description=body.description,
        is_read_only=body.is_read_only,
        created_by=user.username,
    )
    db.add(src)
    db.flush()
    cfg = DataSourceConfiguration(
        data_source_id=src.data_source_id,
        connection_config_encrypted=encrypt_secret(json.dumps(body.connection_config)),
    )
    db.add(cfg)
    db.commit()
    return {"data_source_id": src.data_source_id, "source_name": src.source_name}


@router.post("/sources/{source_id}/test")
def test_data_source(source_id: str, db: Session = Depends(get_db), _user: User = Depends(require_permission("cleaning:read"))):
    src = db.query(DataSourceMaster).filter(DataSourceMaster.data_source_id == source_id).first()
    cfg = db.query(DataSourceConfiguration).filter(DataSourceConfiguration.data_source_id == source_id).first()
    if not src or not cfg:
        raise HTTPException(status_code=404, detail="Data source not found")
    from app.security.crypto import decrypt_secret
    conn = json.loads(decrypt_secret(cfg.connection_config_encrypted) or "{}")
    if src.source_type == "sql_server" and conn.get("connection_url"):
        return test_sql_server_connection(conn["connection_url"])
    if src.source_type == "rest_api" and conn.get("url"):
        df = load_from_rest_api(conn["url"])
        return {"ok": True, "preview_rows": len(df)}
    return {"ok": True, "message": f"Source '{src.source_name}' configuration valid."}


@router.get("/dictionary")
def list_correction_dictionary(db: Session = Depends(get_db), _user: User = Depends(require_permission("reviews:read"))):
    rows = db.query(CorrectionDictionary).order_by(CorrectionDictionary.usage_count.desc()).all()
    return {
        "items": [
            {
                "entry_id": r.entry_id,
                "domain": r.domain,
                "column_name": r.column_name,
                "original_pattern": r.original_pattern,
                "approved_replacement": r.approved_replacement,
                "usage_count": r.usage_count,
                "approved_by": r.approved_by,
            }
            for r in rows
        ]
    }


@router.post("/dictionary")
def add_dictionary_entry(
    body: DictionaryEntryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("reviews:decide")),
):
    entry = CorrectionDictionary(
        domain=body.domain,
        column_name=body.column_name,
        original_pattern=body.original_pattern,
        approved_replacement=body.approved_replacement,
        is_case_sensitive=body.is_case_sensitive,
        approved_by=user.username,
    )
    db.add(entry)
    db.commit()
    return {"entry_id": entry.entry_id}
