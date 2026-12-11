"""Database initialization and baseline seed data."""
from __future__ import annotations

import json
import os

from sqlalchemy.orm import Session

from app.agents.data_cleaning.rules import get_builtin_hotel_rules
from app.core.logging import get_logger
from app.models.ai_automation import NotificationTemplate
from app.models.cleaning import CleaningTemplate, ValidationRule, ValidationRuleVersion
from app.models.core import Role, SystemSetting, User
from app.security.crypto import hash_password
from app.security.rbac import ROLE_PERMISSIONS

logger = get_logger(__name__)


def seed_initial_data(db: Session) -> None:
    """Idempotently seed roles, templates, built-in hotel rules, settings, and bootstrap admin."""
    # 1. Roles
    for role_name in ROLE_PERMISSIONS:
        if not db.query(Role).filter(Role.role_name == role_name).first():
            db.add(Role(role_name=role_name, description=f"Built-in {role_name} role", is_system=True))
    db.commit()

    # 2. Bootstrap initial Super Administrator if Users table is empty
    if db.query(User).count() == 0:
        bootstrap_pw = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "Admin@Workforce2026!")
        admin = User(
            username="admin",
            email="admin@aiworkforcehub.local",
            full_name="System Administrator",
            password_hash=hash_password(bootstrap_pw),
            is_active=True,
        )
        super_role = db.query(Role).filter(Role.role_name == "Super Administrator").first()
        if super_role:
            admin.roles.append(super_role)
        db.add(admin)
        db.commit()
        logger.info("Seeded bootstrap Super Administrator user 'admin'.")

    # 3. Default System Settings
    defaults = [
        ("monitoring.interval_seconds", "60", "scraper", "Default monitoring interval in seconds"),
        ("recovery.max_retries", "3", "scraper", "Default maximum retry attempts"),
        ("cleaning.min_quality_score", "95.0", "cleaning", "Minimum quality score threshold (%)"),
        ("cleaning.auto_safe_formatting", "true", "cleaning", "Automatically apply safe formatting corrections"),
        ("cleaning.preserve_original_data", "true", "cleaning", "Preserve raw original records"),
        ("cleaning.auto_fuzzy_merge", "false", "cleaning", "Disable auto-merging fuzzy duplicates"),
        ("scraper.auto_restart", "false", "scraper", "Disable automatic restart until authorized"),
        ("database.production_writes_enabled", "false", "database", "Disable direct production DB writes by default"),
        ("ui.timezone", "Asia/Kolkata", "ui", "Display timezone"),
        ("ui.default_theme", "dark", "ui", "Default UI theme"),
    ]
    for key, val, cat, desc in defaults:
        if not db.query(SystemSetting).filter(SystemSetting.setting_key == key).first():
            db.add(SystemSetting(setting_key=key, setting_value=val, category=cat, description=desc))

    # 4. Built-in Cleaning Templates
    templates = [
        (
            "Hotel & OTA Master Cleaning",
            "Hotel",
            "Standardizes hotel names, addresses, coordinates, star ratings, descriptions, and OTA prices.",
            {"domain": "Hotel", "use_ai": True, "similarity_threshold": 85.0, "quality_threshold": 95.0},
        ),
        (
            "General Business Dataset Cleaning",
            "General",
            "General-purpose text, numeric, date, email, URL, and duplicate cleaning.",
            {"domain": "General", "use_ai": True, "similarity_threshold": 90.0, "quality_threshold": 95.0},
        ),
    ]
    for t_name, domain, desc, cfg in templates:
        if not db.query(CleaningTemplate).filter(CleaningTemplate.template_name == t_name).first():
            db.add(
                CleaningTemplate(
                    template_name=t_name,
                    domain=domain,
                    description=desc,
                    config_json=json.dumps(cfg),
                    is_built_in=True,
                )
            )

    # 5. Built-in Hotel Validation Rules
    if db.query(ValidationRule).count() == 0:
        for hr in get_builtin_hotel_rules():
            r = ValidationRule(
                rule_name=hr["rule_name"],
                rule_group=hr["rule_group"],
                domain=hr["domain"],
                target_column=hr["target_column"],
                rule_type=hr["rule_type"],
                severity=hr["severity"],
                action=hr["action"],
                rule_config_json=json.dumps(hr["rule_config"]),
                current_version=1,
                created_by="system",
            )
            db.add(r)
            db.flush()
            db.add(
                ValidationRuleVersion(
                    rule_id=r.rule_id,
                    version_number=1,
                    rule_config_json=r.rule_config_json,
                    changed_by="system",
                )
            )

    # 6. Notification Templates
    notif_tpls = [
        ("scraper_failure_alert", "scraper_failure", "in_app", "Scraper Incident: {{scraper_name}}", "{{description}}"),
        ("data_quality_alert", "data_quality_failure", "in_app", "Quality Threshold Missed: {{job_name}}", "Score: {{score}}%"),
    ]
    for code, ev, ch, subj, body in notif_tpls:
        if not db.query(NotificationTemplate).filter(NotificationTemplate.template_code == code).first():
            db.add(NotificationTemplate(template_code=code, event_type=ev, channel=ch, subject_template=subj, body_template=body))

    db.commit()
