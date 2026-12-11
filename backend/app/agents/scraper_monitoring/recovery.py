"""Scraper 14-state machine, recovery policies, job locking, and circuit breaker."""
from __future__ import annotations

import random
import threading
import time
from typing import Any

SCRAPER_STATUSES = {
    "Healthy",
    "Running",
    "Scheduled",
    "Completed",
    "Warning",
    "Failed",
    "Stalled",
    "Delayed",
    "Authentication Required",
    "Access Restricted",
    "Recovering",
    "Paused",
    "Disabled",
    "Unknown",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "Scheduled": {"Running", "Healthy", "Delayed", "Disabled", "Paused", "Failed", "Unknown"},
    "Running": {"Completed", "Healthy", "Warning", "Failed", "Stalled", "Authentication Required", "Access Restricted", "Paused"},
    "Completed": {"Scheduled", "Healthy", "Running", "Warning", "Failed", "Disabled"},
    "Healthy": {"Running", "Scheduled", "Warning", "Failed", "Delayed", "Disabled", "Paused"},
    "Warning": {"Healthy", "Running", "Failed", "Recovering", "Paused", "Disabled", "Completed"},
    "Failed": {"Recovering", "Running", "Scheduled", "Paused", "Disabled", "Healthy", "Authentication Required", "Access Restricted"},
    "Stalled": {"Recovering", "Failed", "Running", "Paused", "Disabled"},
    "Delayed": {"Running", "Healthy", "Warning", "Failed", "Paused", "Disabled"},
    "Authentication Required": {"Paused", "Scheduled", "Running", "Healthy", "Disabled"},
    "Access Restricted": {"Paused", "Scheduled", "Running", "Healthy", "Disabled"},
    "Recovering": {"Running", "Healthy", "Failed", "Paused", "Completed"},
    "Paused": {"Scheduled", "Running", "Healthy", "Disabled"},
    "Disabled": {"Scheduled", "Paused", "Healthy"},
    "Unknown": SCRAPER_STATUSES,
}


def can_transition(current_status: str, next_status: str) -> bool:
    if current_status == next_status:
        return True
    return next_status in ALLOWED_TRANSITIONS.get(current_status, SCRAPER_STATUSES)


# Policies keyed by deterministic error_category
RECOVERY_POLICY_TABLE: dict[str, dict[str, Any]] = {
    "connection_timeout": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "read_timeout": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "network_failure": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_500": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_502": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_503": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_504": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_429": {"action": "rate_limit_backoff", "auto_retry": True, "manual_required": False},
    "db_connection_failure": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "sql_timeout": {"action": "retry_backoff", "auto_retry": True, "manual_required": False},
    "http_401": {"action": "pause_auth_required", "auto_retry": False, "manual_required": True, "next_status": "Authentication Required"},
    "authentication_failure": {"action": "pause_auth_required", "auto_retry": False, "manual_required": True, "next_status": "Authentication Required"},
    "session_expired": {"action": "notify_operator", "auto_retry": False, "manual_required": True, "next_status": "Authentication Required"},
    "http_403": {"action": "stop_access_restricted", "auto_retry": False, "manual_required": True, "next_status": "Access Restricted"},
    "captcha_detected": {"action": "pause_manual_captcha", "auto_retry": False, "manual_required": True, "next_status": "Paused"},
    "xpath_failure": {"action": "create_incident_dev_review", "auto_retry": False, "manual_required": True},
    "css_selector_failure": {"action": "create_incident_dev_review", "auto_retry": False, "manual_required": True},
    "element_not_found": {"action": "create_incident_dev_review", "auto_retry": False, "manual_required": True},
    "unexpected_termination": {"action": "restart_if_authorized", "auto_retry": True, "manual_required": False},
    "missing_output_file": {"action": "investigate_before_retry", "auto_retry": False, "manual_required": True},
}


class ScraperJobLockManager:
    """In-process job locks + circuit breaker preventing duplicate scraper launches and restart loops."""

    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self._failure_streaks: dict[str, int] = {}
        self._circuit_until: dict[str, float] = {}

    def acquire(self, scraper_id: str) -> bool:
        with self._guard:
            lock = self._locks.setdefault(scraper_id, threading.Lock())
        return lock.acquire(blocking=False)

    def release(self, scraper_id: str) -> None:
        lock = self._locks.get(scraper_id)
        if lock and lock.locked():
            lock.release()

    def is_circuit_open(self, scraper_id: str) -> bool:
        until = self._circuit_until.get(scraper_id)
        if until is None:
            return False
        if time.monotonic() >= until:
            self._circuit_until.pop(scraper_id, None)
            self._failure_streaks[scraper_id] = 0
            return False
        return True

    def record_failure(self, scraper_id: str, max_streak: int = 5, cooldown_seconds: int = 300) -> None:
        streak = self._failure_streaks.get(scraper_id, 0) + 1
        self._failure_streaks[scraper_id] = streak
        if streak >= max_streak:
            self._circuit_until[scraper_id] = time.monotonic() + cooldown_seconds

    def record_success(self, scraper_id: str) -> None:
        self._failure_streaks[scraper_id] = 0
        self._circuit_until.pop(scraper_id, None)


job_lock_manager = ScraperJobLockManager()


def compute_retry_delay(
    attempt_number: int,
    *,
    base_seconds: float = 10.0,
    exponential: bool = True,
    max_delay_seconds: float = 300.0,
    jitter: bool = True,
) -> float:
    delay = base_seconds * (2 ** max(attempt_number - 1, 0)) if exponential else base_seconds
    delay = min(delay, max_delay_seconds)
    if jitter:
        delay = delay * random.uniform(0.8, 1.2)
    return round(delay, 2)


def evaluate_recovery_policy(
    error_category: str,
    *,
    attempt_number: int,
    retry_limit: int,
    restart_allowed: bool,
    is_idempotent_safe: bool = True,
) -> dict[str, Any]:
    """Determine controlled recovery action for a classified failure."""
    policy = RECOVERY_POLICY_TABLE.get(
        error_category,
        {"action": "manual_investigation", "auto_retry": False, "manual_required": True},
    )

    if not policy.get("auto_retry"):
        return {
            "should_retry": False,
            "action": policy["action"],
            "manual_required": True,
            "next_status": policy.get("next_status", "Failed"),
            "delay_seconds": 0.0,
            "reason": f"Policy '{policy['action']}' prohibits automatic retry for {error_category}.",
        }

    if attempt_number > retry_limit:
        return {
            "should_retry": False,
            "action": "retry_limit_exceeded",
            "manual_required": True,
            "next_status": "Failed",
            "delay_seconds": 0.0,
            "reason": f"Retry limit ({retry_limit}) exceeded.",
        }

    if error_category == "unexpected_termination" and not restart_allowed:
        return {
            "should_retry": False,
            "action": "restart_not_authorized",
            "manual_required": True,
            "next_status": "Failed",
            "delay_seconds": 0.0,
            "reason": "Automatic restart is disabled for this scraper until explicitly authorized.",
        }

    if not is_idempotent_safe:
        return {
            "should_retry": False,
            "action": "unsafe_non_idempotent",
            "manual_required": True,
            "next_status": "Paused",
            "delay_seconds": 0.0,
            "reason": "Job flagged non-idempotent; manual verification required before retry.",
        }

    delay = compute_retry_delay(attempt_number)
    return {
        "should_retry": True,
        "action": policy["action"],
        "manual_required": False,
        "next_status": "Recovering",
        "delay_seconds": delay,
        "reason": f"Approved retry attempt {attempt_number}/{retry_limit} in {delay}s.",
    }
