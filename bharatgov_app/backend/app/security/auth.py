"""OAuth2-compatible password flow with short-lived JWT access tokens, rotating
refresh tokens and role-based access control (citizen / reviewer / admin).
Authorisation is enforced here, on the backend, never only in the UI."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from app.config import get_settings
from app.db.store import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
ROLES = ("citizen", "reviewer", "admin")


class CurrentUser(BaseModel):
    user_id: str
    username: str
    role: str
    display_name: str | None = None


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_access_token(user: dict) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": user["user_id"], "usr": user["username"], "role": user["role"], "typ": "access",
               "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes), "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def _hash_token(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def issue_refresh_token(user_id: str) -> str:
    s = get_settings()
    token = secrets.token_urlsafe(48)
    get_db().refresh_tokens.insert_one({
        "token_hash": _hash_token(token), "user_id": user_id, "revoked": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=s.refresh_token_days)).isoformat()})
    return token


def rotate_refresh_token(token: str) -> dict:
    db = get_db()
    rec = db.refresh_tokens.find_one({"token_hash": _hash_token(token)})
    if not rec or rec["revoked"] or datetime.fromisoformat(rec["expires_at"]) < datetime.now(timezone.utc):
        if rec and rec["revoked"]:  # reuse of a rotated token: revoke the whole family
            db.refresh_tokens.update_many({"user_id": rec["user_id"]}, {"$set": {"revoked": True}})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    db.refresh_tokens.update_one({"token_hash": rec["token_hash"]}, {"$set": {"revoked": True}})
    user = db.users.find_one({"user_id": rec["user_id"]}, {"_id": 0})
    if not user or user.get("disabled"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User unavailable")
    return user


def revoke_refresh_token(token: str) -> None:
    get_db().refresh_tokens.update_one({"token_hash": _hash_token(token)}, {"$set": {"revoked": True}})


def decode_token(token: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except JWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"}) from e
    if payload.get("typ") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong token type")
    return payload


def get_current_user(token: str | None = Depends(oauth2_scheme)) -> CurrentUser:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    p = decode_token(token)
    user = get_db().users.find_one({"user_id": p["sub"]}, {"_id": 0, "password_hash": 0})
    if not user or user.get("disabled"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User unavailable")
    return CurrentUser(user_id=user["user_id"], username=user["username"], role=user["role"],
                       display_name=user.get("display_name"))


def get_optional_user(token: str | None = Depends(oauth2_scheme)) -> CurrentUser | None:
    if not token:
        return None
    try:
        return get_current_user(token)
    except HTTPException:
        return None


def require_roles(*roles: str) -> Callable[[CurrentUser], CurrentUser]:
    def dep(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            from app.core import audit
            audit.record("access_denied", action=f"role {user.role} lacks {roles}", user_id=user.user_id)
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user
    return dep


def create_user(username: str, password: str, role: str, display_name: str | None = None) -> dict:
    if role not in ROLES:
        raise ValueError("bad role")
    if len(password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    user = {"user_id": uuid.uuid4().hex, "username": username.lower().strip(), "role": role,
            "display_name": display_name or username, "password_hash": hash_password(password),
            "created_at": datetime.now(timezone.utc).isoformat(), "disabled": False}
    get_db().users.insert_one(dict(user))
    user.pop("password_hash")
    return user
