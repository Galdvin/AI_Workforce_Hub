"""Role-Based Access Control (RBAC) definitions and FastAPI dependencies."""
from __future__ import annotations

from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.core import User
from app.security.crypto import decode_token

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "Super Administrator": {"*"},
    "Administrator": {
        "agents:read", "agents:execute", "agents:configure",
        "cleaning:read", "cleaning:write", "cleaning:export", "cleaning:publish",
        "rules:read", "rules:write", "reviews:read", "reviews:decide",
        "scrapers:read", "scrapers:write", "scrapers:control",
        "incidents:read", "incidents:manage",
        "reports:read", "ai:configure", "notifications:configure",
        "users:read", "users:write", "audit:read", "settings:write",
    },
    "Developer": {
        "agents:read", "agents:execute",
        "cleaning:read", "cleaning:write", "cleaning:export",
        "rules:read", "rules:write", "reviews:read",
        "scrapers:read", "scrapers:write", "scrapers:control",
        "incidents:read", "incidents:manage", "reports:read",
    },
    "Data Analyst": {
        "agents:read", "agents:execute",
        "cleaning:read", "cleaning:write", "cleaning:export",
        "rules:read", "reviews:read", "reviews:decide",
        "reports:read",
    },
    "Operations User": {
        "agents:read", "agents:execute",
        "scrapers:read", "scrapers:control",
        "incidents:read", "incidents:manage",
        "cleaning:read", "reports:read",
    },
    "Reviewer": {
        "agents:read", "cleaning:read", "reviews:read", "reviews:decide", "reports:read",
    },
    "Read-only User": {
        "agents:read", "cleaning:read", "rules:read", "reviews:read",
        "scrapers:read", "incidents:read", "reports:read",
    },
}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication credentials required")
    try:
        payload = decode_token(creds.credentials)
        if payload.get("type") != "access":
            raise ValueError("Invalid token type")
        username = payload.get("sub")
        if not username:
            raise ValueError("Missing subject")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc

    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active or user.is_locked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or locked")
    return user


def user_has_permission(user: User, permission: str) -> bool:
    for role in user.roles:
        perms = ROLE_PERMISSIONS.get(role.role_name, set())
        if "*" in perms or permission in perms:
            return True
    return False


def require_permission(permission: str) -> Callable[[User], User]:
    def _checker(user: User = Depends(get_current_user)) -> User:
        if not user_has_permission(user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return user

    return _checker
