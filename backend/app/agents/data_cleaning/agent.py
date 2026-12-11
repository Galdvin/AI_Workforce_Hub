"""Agent 01: Data Cleaning & Validation Agent implementation."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.agents.base.interface import AgentContext, AgentExecutionResult, BaseAgent
from app.agents.data_cleaning.deterministic import (
    clean_date_value,
    clean_numeric_value,
    clean_text_value,
    is_null_placeholder,
    normalize_phone,
)
from app.agents.data_cleaning.duplicates import detect_duplicates
from app.agents.data_cleaning.exporter import export_cleaning_package
from app.agents.data_cleaning.profiler import detect_language_code, profile_dataframe
from app.agents.data_cleaning.quality import compute_quality_metrics
from app.agents.data_cleaning.rules import evaluate_rule, get_builtin_hotel_rules
from app.ai_providers.gateway import ai_gateway
from app.connectors.loader import load_dataframe_from_file
from app.core.config import get_settings
from app.models.cleaning import (
    CleaningExport,
    CleaningJob,
    CleaningResult,
    CorrectionDictionary,
    DataProfilingResult,
    DataQualityMetric,
    DataReviewQueue,
    DuplicateGroup,
    DuplicateGroupRecord,
    ValidationResult,
    ValidationRule,
)


def _infer_col_kind(col_name: str, detected_type: str) -> str:
    low = col_name.lower()
    if "email" in low:
        return "email"
    if "url" in low or "website" in low or "link" in low:
        return "url"
    if "phone" in low or "mobile" in low or "tel" in low:
        return "phone"
    if "date" in low or "check_in" in low or "check_out" in low or detected_type == "date":
        return "date"
    if any(k in low for k in ("price", "rate", "amount", "cost", "latitude", "longitude", "rating", "count")) or detected_type in {"numeric", "integer"}:
        return "numeric"
    return "text"


class DataCleaningAgent(BaseAgent):
    agent_id = "agent-data-cleaning"
    agent_name = "Data Cleaning & Validation Agent"
    agent_type = "data_cleaning"
    description = (
        "Profiles datasets, performs deterministic and AI-assisted cleaning, evaluates configurable "
        "validation rules, detects duplicates, scores data quality, routes uncertain edits to human "
        "review, and exports sanitized results."
    )
    version = "1.0.0"

    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["job_id"],
            "properties": {
                "job_id": {"type": "string"},
                "use_ai": {"type": "boolean", "default": True},
                "domain": {"type": "string", "default": "General"},
            },
        }

    def output_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "total_records": {"type": "integer"},
                "original_quality_score": {"type": "number"},
                "final_quality_score": {"type": "number"},
                "review_required_records": {"type": "integer"},
            },
        }

    def health_check(self, db: Session) -> dict[str, Any]:
        pending_reviews = db.query(DataReviewQueue).filter(DataReviewQueue.review_status == "Pending").count()
        active_rules = db.query(ValidationRule).filter(ValidationRule.is_active == True).count()  # noqa: E712
        return {
            "agent_id": self.agent_id,
            "status": "Healthy",
            "pending_reviews": pending_reviews,
            "active_validation_rules": active_rules,
            "ai_providers_configured": len(ai_gateway.get_active_providers(db)),
        }

    async def execute(self, context: AgentContext, db: Session) -> AgentExecutionResult:
        settings = get_settings()
        job_id = context.payload.get("job_id")
        if not job_id:
            return AgentExecutionResult(status="Failed", error_message="Missing job_id in payload")

        job = db.query(CleaningJob).filter(CleaningJob.job_id == job_id).first()
        if not job:
            return AgentExecutionResult(status="Failed", error_message=f"CleaningJob {job_id} not found")

        job.status = "Running"
        job.execution_id = context.execution_id
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        cfg = json.loads(job.config_json) if job.config_json else {}
        cfg.update(context.payload)
        domain = cfg.get("domain", "General")
        use_ai = bool(cfg.get("use_ai", True))
        sheet_name = cfg.get("sheet_name")
        selected_columns = cfg.get("selected_columns")
        export_format = cfg.get("export_format", "xlsx")
        quality_threshold = float(cfg.get("quality_threshold", settings.default_min_quality_score))

        # 1. Load dataset
        if cfg.get("records"):
            df = pd.DataFrame(cfg["records"]).fillna("").astype(str)
        elif job.source_file_path:
            df = load_dataframe_from_file(
                Path(job.source_file_path),
                source_format=job.source_format,
                sheet_name=sheet_name,
                selected_columns=selected_columns,
            )
        else:
            job.status = "Failed"
            job.error_message = "No source file or inline records provided."
            db.commit()
            return AgentExecutionResult(status="Failed", error_message=job.error_message)

        # 2. Profile before cleaning
        profile = profile_dataframe(df)
        db.add(
            DataProfilingResult(
                job_id=job.job_id,
                summary_json=json.dumps(profile["summary"], default=str),
                column_profiles_json=json.dumps(profile["column_profiles"], default=str),
                language_distribution_json=json.dumps(profile["language_distribution"], default=str),
                anomalies_json=json.dumps(profile["anomalies"], default=str),
            )
        )
        db.commit()

        col_types = {p["column_name"]: p["detected_type"] for p in profile["column_profiles"]}
        col_kinds = {c: _infer_col_kind(c, col_types.get(c, "string")) for c in df.columns}

        # Load reusable correction dictionary & active rules
        dict_entries = db.query(CorrectionDictionary).all()
        db_rules = (
            db.query(ValidationRule)
            .filter(ValidationRule.is_active == True)  # noqa: E712
            .all()
        )
        active_rules: list[dict[str, Any]] = [
            {
                "rule_id": r.rule_id,
                "rule_name": r.rule_name,
                "domain": r.domain,
                "target_column": r.target_column,
                "rule_type": r.rule_type,
                "severity": r.severity,
                "action": r.action,
                "rule_config": json.loads(r.rule_config_json),
            }
            for r in db_rules
            if r.domain in {"General", domain}
        ]
        if domain.lower() == "hotel":
            existing_names = {r["rule_name"] for r in active_rules}
            for hr in get_builtin_hotel_rules():
                if hr["rule_name"] not in existing_names and (
                    not hr.get("target_column") or hr["target_column"] in df.columns
                ):
                    active_rules.append(hr)

        original_rows = df.to_dict(orient="records")
        job.total_records = len(original_rows)
        db.commit()

        cleaned_rows: list[dict[str, Any]] = []
        rejected_rows: list[dict[str, Any]] = []
        review_rows_export: list[dict[str, Any]] = []
        all_validation_issues: list[dict[str, Any]] = []
        seen_uniques: dict[str, set[str]] = {}
        format_issue_count = 0
        corrected_count = 0
        review_count = 0
        rejected_count = 0
        ai_requests = 0
        ai_tokens = 0
        ai_cost = 0.0
        job_stopped = False

        # 3. Clean + Validate record by record
        for row_idx, orig in enumerate(original_rows):
            if row_idx > 0 and row_idx % 250 == 0:
                current_status = db.query(CleaningJob.status).filter(CleaningJob.job_id == job.job_id).scalar()
                if current_status == "Cancelled":
                    job_stopped = True
                    break
                job.processed_records = row_idx
                job.corrected_records = corrected_count
                job.rejected_records = rejected_count
                db.commit()
            cleaned: dict[str, Any] = {}
            row_changes: dict[str, list[str]] = {}
            semantic_candidates: list[tuple[str, str]] = []

            for col in df.columns:
                raw_val = orig.get(col, "")
                kind = col_kinds.get(col, "text")

                if kind == "numeric":
                    allow_neg = "lat" in col.lower() or "lon" in col.lower()
                    max_dec = 6 if allow_neg else 2
                    nres = clean_numeric_value(raw_val, allow_negative=allow_neg, max_decimals=max_dec)
                    if nres["valid"] and nres["value"] is not None:
                        cleaned[col] = str(nres["value"])
                        if nres["changes"]:
                            row_changes[col] = nres["changes"]
                            format_issue_count += 1
                    else:
                        cleaned[col] = str(raw_val).strip()
                        if nres["error"]:
                            format_issue_count += 1

                elif kind == "date":
                    dres = clean_date_value(raw_val, configured_formats=cfg.get("date_formats"))
                    cleaned[col] = dres["value"] if dres["value"] is not None else ""
                    if dres["changes"]:
                        row_changes[col] = dres["changes"]
                        format_issue_count += 1
                    elif not dres["valid"]:
                        format_issue_count += 1

                elif kind == "phone":
                    p_val, p_ok = normalize_phone(str(raw_val))
                    cleaned[col] = p_val
                    if p_val != str(raw_val).strip():
                        row_changes[col] = ["normalized_phone"]
                        format_issue_count += 1
                    if not p_ok:
                        format_issue_count += 1

                else:
                    c_val, c_changes = clean_text_value(raw_val)
                    # Apply reusable correction dictionary
                    for entry in dict_entries:
                        if entry.column_name and entry.column_name != col:
                            continue
                        flags = 0 if entry.is_case_sensitive else re.IGNORECASE
                        if re.fullmatch(re.escape(entry.original_pattern), c_val, flags=flags):
                            c_val = entry.approved_replacement
                            c_changes.append("applied_correction_dictionary")
                            entry.usage_count += 1
                            break

                    cleaned[col] = c_val
                    if c_changes:
                        row_changes[col] = c_changes
                        format_issue_count += 1

                    # Check if semantic AI review is warranted (non-English descriptions or suspicious noisy prose)
                    if (
                        use_ai
                        and not is_null_placeholder(c_val)
                        and len(c_val) >= 20
                        and any(k in col.lower() for k in ("description", "review", "summary", "notes", "address"))
                    ):
                        lang = detect_language_code(c_val)
                        if lang not in {"unknown", "en"} or "  " in str(raw_val) or "???" in c_val:
                            semantic_candidates.append((col, c_val))

            # Optional AI refinement for unresolved semantic candidates
            if semantic_candidates and ai_gateway.get_active_providers(db):
                for s_col, s_val in semantic_candidates[:2]:
                    ai_requests += 1
                    sugg = await ai_gateway.clean_text_semantic(
                        db,
                        agent_id=self.agent_id,
                        execution_id=context.execution_id,
                        record_id=f"{job.job_id}:{row_idx}",
                        column_name=s_col,
                        original_value=s_val,
                        field_type=s_col,
                        context=f"domain={domain}",
                    )
                    if sugg and sugg.suggested_value != s_val:
                        review_count += 1
                        db.add(
                            DataReviewQueue(
                                job_id=job.job_id,
                                row_index=row_idx,
                                column_name=s_col,
                                original_value=s_val,
                                suggested_value=sugg.suggested_value,
                                issue_category=sugg.issue_category,
                                correction_type=sugg.correction_type,
                                explanation=sugg.explanation,
                                confidence_estimate=sugg.confidence_estimate,
                                validation_status="PendingValidation",
                                has_critical_failure=False,
                                review_status="Pending",
                                model_provider=sugg.model_provider,
                                model_identifier=sugg.model_identifier,
                            )
                        )
                        review_rows_export.append({
                            "row_index": row_idx,
                            "column_name": s_col,
                            "original_value": s_val,
                            "suggested_value": sugg.suggested_value,
                            "issue_category": sugg.issue_category,
                            "confidence": sugg.confidence_estimate,
                        })

            # Evaluate validation rules on cleaned row
            row_issues: list[dict[str, Any]] = []
            for rule in active_rules:
                if rule.get("target_column") and rule["target_column"] not in cleaned:
                    continue
                iss = evaluate_rule(rule, cleaned, row_idx, seen_uniques)
                if iss:
                    row_issues.append(iss)
                    all_validation_issues.append(iss)
                    db.add(
                        ValidationResult(
                            job_id=job.job_id,
                            row_index=row_idx,
                            rule_id=iss.get("rule_id"),
                            column_name=iss.get("column_name"),
                            severity=iss["severity"],
                            action_taken=iss["action_taken"],
                            message=iss["message"],
                            original_value=iss.get("original_value"),
                        )
                    )
                    if iss["action_taken"] == "FlagReview":
                        review_count += 1
                        db.add(
                            DataReviewQueue(
                                job_id=job.job_id,
                                row_index=row_idx,
                                column_name=iss.get("column_name") or "_row",
                                original_value=iss.get("original_value"),
                                suggested_value=iss.get("original_value"),
                                issue_category=iss["rule_name"],
                                correction_type="rule_flagged",
                                explanation=iss["message"],
                                confidence_estimate=0.0,
                                validation_status=iss["severity"],
                                has_critical_failure=(iss["severity"] == "Critical"),
                                review_status="Pending",
                            )
                        )
                        review_rows_export.append({
                            "row_index": row_idx,
                            "column_name": iss.get("column_name"),
                            "original_value": iss.get("original_value"),
                            "issue": iss["message"],
                            "severity": iss["severity"],
                        })
                    if iss["action_taken"] == "StopJob":
                        job_stopped = True

            has_critical = any(i["severity"] == "Critical" for i in row_issues)
            is_rejected = any(i["action_taken"] in {"Reject", "Quarantine"} for i in row_issues)
            if is_rejected:
                record_status = "Rejected"
                rejected_count += 1
                rejected_rows.append({"row_index": row_idx, **cleaned, "_errors": "; ".join(i["message"] for i in row_issues)})
            elif any(i["action_taken"] == "FlagReview" for i in row_issues):
                record_status = "ReviewRequired"
            elif row_changes:
                record_status = "Corrected"
                corrected_count += 1
            else:
                record_status = "Clean"

            if row_changes and record_status != "Rejected":
                corrected_count += 0  # already counted when status == Corrected

            row_score = max(0.0, round(100.0 - (len(row_issues) * 15.0) - (5.0 if has_critical else 0.0), 2))
            cleaned_rows.append(cleaned)
            db.add(
                CleaningResult(
                    job_id=job.job_id,
                    row_index=row_idx,
                    original_row_json=json.dumps(orig, default=str),
                    cleaned_row_json=json.dumps(cleaned, default=str),
                    changes_json=json.dumps(row_changes, default=str),
                    record_status=record_status,
                    record_quality_score=row_score,
                    has_critical_failure=has_critical,
                )
            )
            if job_stopped:
                break

        # 4. Duplicate Detection
        dup_groups = detect_duplicates(
            cleaned_rows,
            key_columns=cfg.get("duplicate_key_columns"),
            similarity_threshold=float(cfg.get("similarity_threshold", 85.0)),
        )
        dup_row_indices: set[int] = set()
        dup_export_rows: list[dict[str, Any]] = []
        for grp in dup_groups:
            dg = DuplicateGroup(
                job_id=job.job_id,
                match_type=grp["match_type"],
                similarity_score=grp["similarity_score"],
                match_keys_json=json.dumps(grp["match_keys"]),
                resolution_status="Pending",
            )
            db.add(dg)
            db.flush()
            for idx_pos, r_idx in enumerate(grp["row_indices"]):
                dup_row_indices.add(r_idx)
                db.add(
                    DuplicateGroupRecord(
                        group_id=dg.group_id,
                        row_index=r_idx,
                        is_primary=(idx_pos == 0),
                        record_snapshot_json=json.dumps(cleaned_rows[r_idx], default=str),
                    )
                )
                dup_export_rows.append({
                    "group_id": dg.group_id,
                    "match_type": grp["match_type"],
                    "similarity": grp["similarity_score"],
                    "row_index": r_idx,
                    **cleaned_rows[r_idx],
                })

        # 5. Quality Scoring
        q_metrics = compute_quality_metrics(
            original_rows=original_rows[: len(cleaned_rows)],
            cleaned_rows=cleaned_rows,
            validation_issues=all_validation_issues,
            duplicate_row_count=len(dup_row_indices),
            format_issue_count=format_issue_count,
            threshold=quality_threshold,
        )
        db.add(
            DataQualityMetric(
                job_id=job.job_id,
                completeness_score=q_metrics["completeness_score"],
                validity_score=q_metrics["validity_score"],
                consistency_score=q_metrics["consistency_score"],
                uniqueness_score=q_metrics["uniqueness_score"],
                language_format_score=q_metrics["language_format_score"],
                overall_original_score=q_metrics["overall_original_score"],
                overall_final_score=q_metrics["overall_final_score"],
                column_metrics_json=json.dumps(q_metrics["column_metrics"]),
                passed_threshold=q_metrics["passed_threshold"],
            )
        )

        # 6. Export package
        exports = export_cleaning_package(
            job_id=job.job_id,
            cleaned_rows=cleaned_rows,
            rejected_rows=rejected_rows,
            review_rows=review_rows_export,
            duplicate_rows=dup_export_rows,
            quality_summary=q_metrics,
            audit_rows=[{
                "job_id": job.job_id,
                "execution_id": context.execution_id,
                "trigger_mode": context.trigger_mode.value,
                "triggered_by": context.triggered_by,
                "total_records": len(cleaned_rows),
                "corrected_records": corrected_count,
                "rejected_records": rejected_count,
                "review_required_records": review_count,
                "duplicate_records": len(dup_row_indices),
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }],
            export_format=export_format,
        )
        for ex in exports:
            db.add(
                CleaningExport(
                    job_id=job.job_id,
                    export_type=ex["export_type"],
                    file_name=ex["file_name"],
                    file_path=ex["file_path"],
                    record_count=ex["record_count"],
                    exported_by=context.triggered_by,
                )
            )

        job.status = "StoppedByRule" if job_stopped else "Completed"
        job.total_records = len(original_rows)
        job.processed_records = len(cleaned_rows)
        job.corrected_records = corrected_count
        job.rejected_records = rejected_count
        job.review_required_records = review_count
        job.duplicate_records = len(dup_row_indices)
        job.original_quality_score = q_metrics["overall_original_score"]
        job.final_quality_score = q_metrics["overall_final_score"]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

        return AgentExecutionResult(
            status="Completed" if not job_stopped else "Partial",
            summary={
                "job_id": job.job_id,
                "total_records": job.total_records,
                "processed_records": job.processed_records,
                "corrected_records": job.corrected_records,
                "rejected_records": job.rejected_records,
                "review_required_records": job.review_required_records,
                "duplicate_records": job.duplicate_records,
                "original_quality_score": job.original_quality_score,
                "final_quality_score": job.final_quality_score,
            },
            ai_requests_count=ai_requests,
            ai_tokens_used=ai_tokens,
            ai_estimated_cost_usd=ai_cost,
        )
