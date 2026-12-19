from __future__ import annotations

from datetime import timedelta
from collections import deque
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .deps import get_db
from . import recovery
from .models import AuditEvent, AuthSession, User
from .security import (create_access_token, decode_access_token, hash_password, hash_refresh_token,
                       new_refresh_token, utcnow, verify_password)

router = APIRouter(prefix="/api/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
ACCESS_COOKIE = "diskwise_access"
REFRESH_COOKIE = "diskwise_refresh"


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        import re
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("A valid email address is required")
        return value


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class PasswordResetIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    recovery_code: str = Field(min_length=6, max_length=64)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        return value.strip().lower()


class RecoveryCodesIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        import re
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("A valid email address is required")
        return value


def _check_auth_rate_limit(request: Request, limit: int, window_seconds: int = 60) -> None:
    """Per-process throttle; retain an edge/distributed limiter for multi-instance deployments."""
    host = request.client.host if request.client else "unknown"
    if request.app.state.settings.trust_proxy:
        # Only honoured when the operator states a trusted reverse proxy sets this header
        # (nginx.conf overwrites it with $remote_addr, so clients cannot spoof it).
        forwarded = request.headers.get("x-real-ip") or ""
        host = forwarded.strip()[:64] or host
    key = f"{request.url.path}:{host}"
    now = time.monotonic()
    buckets = request.app.state.auth_rate_buckets
    with request.app.state.auth_rate_lock:
        # Expire inactive keys as well as timestamps in the current bucket;
        # otherwise random source addresses can grow this process-local map
        # without bound. Keep a hard ceiling as a second safety net.
        if len(buckets) > 1024:
            for old_key, old_bucket in list(buckets.items()):
                if not old_bucket or now - old_bucket[-1] >= window_seconds:
                    buckets.pop(old_key, None)
            while len(buckets) > 4096:
                buckets.pop(next(iter(buckets)))
        bucket = buckets.setdefault(key, deque())
        while bucket and now - bucket[0] >= window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(429, "Too many authentication attempts. Try again later.")
        bucket.append(now)


def _cookie_settings(request: Request):
    settings = request.app.state.settings
    return {"httponly": True, "secure": settings.auth_cookie_secure, "samesite": "lax"}


def _issue(response: Response, request: Request, db: Session, user: User, existing: AuthSession | None = None):
    settings = request.app.state.settings
    refresh = new_refresh_token()
    expires = utcnow() + timedelta(days=settings.auth_refresh_days)
    if existing:
        existing.refresh_token_hash = hash_refresh_token(refresh)
        existing.expires_at = expires
        existing.revoked_at = None
        session = existing
    else:
        session = AuthSession(user_id=user.id, refresh_token_hash=hash_refresh_token(refresh), expires_at=expires,
                              user_agent=request.headers.get("user-agent", "")[:500])
        db.add(session)
        db.flush()
    access = create_access_token(user.id, session.id, settings.auth_secret_key, settings.auth_access_minutes)
    cookies = _cookie_settings(request)
    response.set_cookie(ACCESS_COOKIE, access, max_age=settings.auth_access_minutes * 60, path="/api", **cookies)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=settings.auth_refresh_days * 86400, path="/api/auth", **cookies)


def _audit(db: Session, user_id: int | None, action: str, detail: dict | None = None):
    db.add(AuditEvent(user_id=user_id, action=action, detail=detail or {}))


def get_current_user(request: Request, db: Session = Depends(get_db),
                     credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    token = credentials.credentials if credentials else request.cookies.get(ACCESS_COOKIE)
    identity = decode_access_token(token, request.app.state.settings.auth_secret_key) if token else None
    if not identity:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    user_id, session_id = identity
    session = db.get(AuthSession, session_id)
    if not session or session.user_id != user_id or session.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Session expired or revoked")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utcnow().tzinfo)
    if expires_at <= utcnow():
        raise HTTPException(status_code=401, detail="Session expired or revoked")
    db.info["owner_id"] = user_id
    request.state.auth_session_id = session.id
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid or inactive account")
    return user


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator permission required")
    return user


@router.get("/admin/users")
def list_users(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    users = db.scalars(select(User).order_by(User.id)).all()
    return [{"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active, "created_at": u.created_at}
            for u in users]


@router.patch("/admin/users/{user_id}/status")
def set_user_status(user_id: int, active: bool, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    if user_id == admin.id and not active:
        raise HTTPException(409, "Administrators cannot disable their own account")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    target.is_active = active
    if not active:
        db.query(AuthSession).filter(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None)).update(
            {"revoked_at": utcnow()}, synchronize_session=False)
    _audit(db, admin.id, "admin.user_status_changed", {"target_user_id": target.id, "active": active})
    db.commit()
    return {"id": target.id, "is_active": target.is_active}




@router.get("/sessions")
def list_sessions(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """List the signed-in researcher's sessions without exposing token material."""
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
                      .order_by(AuthSession.created_at.desc()).limit(100)).all()
    return [{"id": row.id, "created_at": row.created_at, "expires_at": row.expires_at,
             "user_agent": row.user_agent, "current": row.id == getattr(request.state, "auth_session_id", None)}
            for row in rows]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(AuthSession).where(AuthSession.id == session_id, AuthSession.user_id == user.id,
                                                AuthSession.revoked_at.is_(None)))
    if not row:
        raise HTTPException(404, "Active session not found")
    row.revoked_at = utcnow()
    _audit(db, user.id, "auth.session_revoked", {"session_id": session_id})
    db.commit()


@router.get("/audit-events")
def list_audit_events(limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    """Return only the current user's security audit events."""
    from sqlalchemy import func
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    stmt = select(AuditEvent).where(AuditEvent.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditEvent.id.desc()).limit(limit).offset(offset)).all()
    return {"items": [{"id": row.id, "action": row.action, "detail": row.detail, "created_at": row.created_at}
                      for row in rows], "total": total, "limit": limit, "offset": offset}


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _check_auth_rate_limit(request, limit=5)
    email = str(body.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password), role="researcher")
    db.add(user)
    db.flush()
    _audit(db, user.id, "account.registered")
    codes = recovery.issue_codes(db, user.id)
    _issue(response, request, db, user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    # The recovery codes are shown to the researcher once, here. Only their hashes are stored.
    return {"id": user.id, "email": user.email, "role": user.role, "recovery_codes": codes}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _check_auth_rate_limit(request, limit=10)
    email = str(body.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    # A fixed dummy hash verification prevents the obvious user-enumeration timing shortcut.
    if not user:
        verify_password(body.password, "pbkdf2_sha256$310000$MDEyMzQ1Njc4OWFiY2RlZg$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
        raise HTTPException(401, "Invalid email or password")
    now = utcnow()
    locked_until = user.locked_until
    if locked_until and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=now.tzinfo)
    if locked_until and locked_until > now:
        raise HTTPException(429, "Account temporarily locked. Try again later.")
    if not verify_password(body.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.failed_login_attempts = 0
            user.locked_until = now + timedelta(minutes=15)
        _audit(db, user.id, "auth.login_failed")
        db.commit()
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account is disabled")
    user.failed_login_attempts = 0
    user.locked_until = None
    _audit(db, user.id, "auth.login_succeeded")
    _issue(response, request, db, user)
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    _check_auth_rate_limit(request, limit=30)
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(401, "Refresh session missing")
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_refresh_token(raw),
                                                   AuthSession.revoked_at.is_(None)))
    expires_at = session.expires_at if session else None
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utcnow().tzinfo)
    if not session or expires_at <= utcnow():
        response.delete_cookie(ACCESS_COOKIE, path="/api")
        response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
        raise HTTPException(401, "Refresh session expired or revoked")
    created = session.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=utcnow().tzinfo)
    if utcnow() - created > timedelta(days=request.app.state.settings.auth_session_max_days):
        session.revoked_at = utcnow()          # absolute cap: a sliding refresh cannot extend a session forever
        db.commit()
        response.delete_cookie(ACCESS_COOKIE, path="/api")
        response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
        raise HTTPException(401, "Session reached its maximum lifetime; sign in again")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        session.revoked_at = utcnow()
        db.commit()
        raise HTTPException(401, "Account unavailable")
    _issue(response, request, db, user, existing=session)
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_refresh_token(raw),
                                                       AuthSession.revoked_at.is_(None)))
        if session:
            session.revoked_at = utcnow()
            _audit(db, session.user_id, "auth.logout")
            db.commit()
    response.delete_cookie(ACCESS_COOKIE, path="/api", httponly=True, secure=request.app.state.settings.auth_cookie_secure, samesite="lax")
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", httponly=True, secure=request.app.state.settings.auth_cookie_secure, samesite="lax")


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "role": user.role}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Change the signed-in researcher's password. Every other session is signed out; this one stays signed in.
    A wrong current password answers 403 (not 401) so the web app does not mistake it for an expired session."""
    _check_auth_rate_limit(request, limit=5)
    if not verify_password(body.current_password, user.password_hash):
        _audit(db, user.id, "auth.password_change_failed")
        db.commit()
        raise HTTPException(403, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(422, "The new password must be different from the current one")
    user.password_hash = hash_password(body.new_password)
    current = getattr(request.state, "auth_session_id", None)
    others = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None),
                                                    AuthSession.id != current)).all()
    now = utcnow()
    for row in others:
        row.revoked_at = now
    _audit(db, user.id, "auth.password_changed", {"sessions_signed_out": len(others)})
    db.commit()
    return {"sessions_signed_out": len(others)}


@router.post("/password-reset")
def reset_password(body: PasswordResetIn, request: Request, db: Session = Depends(get_db)):
    """Set a new password with a one-time recovery code, for a researcher who forgot theirs. Signs every session out.
    All failures answer the same 400, so the response does not reveal whether an email has an account."""
    _check_auth_rate_limit(request, limit=5)
    invalid = HTTPException(400, "The email address or recovery code is not valid")
    user = db.scalar(select(User).where(User.email == body.email))
    if not user or not user.is_active:
        recovery.burn_time()
        raise invalid
    now = utcnow()
    locked_until = user.locked_until
    if locked_until and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=now.tzinfo)
    if locked_until and locked_until > now:
        raise HTTPException(429, "Account temporarily locked. Try again later.")
    matched = recovery.find_unused(db, user.id, body.recovery_code)
    if matched is None:
        user.failed_login_attempts += 1             # shares the sign-in counter, so codes cannot be guessed quickly
        if user.failed_login_attempts >= 5:
            user.failed_login_attempts = 0
            user.locked_until = now + timedelta(minutes=15)
        _audit(db, user.id, "auth.password_reset_failed")
        db.commit()
        raise invalid
    matched.used_at = now
    user.password_hash = hash_password(body.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    sessions = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))).all()
    for row in sessions:
        row.revoked_at = now
    db.flush()
    left = recovery.remaining(db, user.id)
    _audit(db, user.id, "auth.password_reset", {"sessions_signed_out": len(sessions), "recovery_codes_left": left})
    db.commit()
    return {"recovery_codes_left": left}


@router.get("/recovery-codes")
def recovery_codes_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    generated = recovery.last_generated(db, user.id)
    return {"remaining": recovery.remaining(db, user.id), "total": recovery.CODE_COUNT, "generated_at": generated}


@router.post("/recovery-codes")
def regenerate_recovery_codes(body: RecoveryCodesIn, request: Request, db: Session = Depends(get_db),
                              user: User = Depends(get_current_user)):
    """Make a fresh set of recovery codes (the old ones stop working). Needs the current password.
    A wrong password answers 403, not 401, so the web app does not mistake it for an expired session."""
    _check_auth_rate_limit(request, limit=5)
    if not verify_password(body.password, user.password_hash):
        _audit(db, user.id, "auth.recovery_codes_failed")
        db.commit()
        raise HTTPException(403, "Password is incorrect")
    codes = recovery.issue_codes(db, user.id)
    _audit(db, user.id, "auth.recovery_codes_generated")
    db.commit()
    return {"recovery_codes": codes}
