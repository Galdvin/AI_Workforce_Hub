"""Authentication endpoints: login, refresh, logout, me."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.core import User
from app.security.crypto import create_access_token, create_refresh_token, decode_token, verify_password
from app.security.rbac import get_current_user, ROLE_PERMISSIONS
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ident = body.username.strip()
    user = db.query(User).filter(or_(User.username == ident, User.email == ident)).first()
    if not user or not verify_password(body.password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= 10:
                user.is_locked = True
            db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    if not user.is_active or user.is_locked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive or locked")

    user.failed_login_count = 0
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    roles = [r.role_name for r in user.roles]
    access_token = create_access_token(user.username, roles, {"uid": user.user_id})
    refresh_token = create_refresh_token(user.username)
    record_audit_event(
        db,
        action="user.login",
        resource_type="User",
        resource_id=user.user_id,
        user_id=user.user_id,
        username=user.username,
        ip_address=request.client.host if request.client else None,
        details={"roles": roles},
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": {
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "roles": roles,
        },
    }


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError("Invalid token type")
        username = payload["sub"]
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active or user.is_locked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")
    roles = [r.role_name for r in user.roles]
    return {
        "access_token": create_access_token(user.username, roles, {"uid": user.user_id}),
        "token_type": "bearer",
    }


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record_audit_event(
        db,
        action="user.logout",
        resource_type="User",
        resource_id=user.user_id,
        user_id=user.user_id,
        username=user.username,
    )
    return {"status": "logged_out"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    roles = [r.role_name for r in user.roles]
    perms: set[str] = set()
    for r in roles:
        perms |= ROLE_PERMISSIONS.get(r, set())
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "roles": roles,
        "permissions": sorted(perms),
    }
