import hashlib
import secrets
from datetime import timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert

from .config import settings
from .database import SessionLocal
from .models import Credential, RateBucket, User, now

hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(24))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify(password, hashed):
    try:
        return hasher.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def access_token(user):
    return jwt.encode(
        {
            "sub": user.id,
            "type": "access",
            "iat": now(),
            "exp": now() + timedelta(minutes=settings.access_minutes),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    try:
        payload = jwt.decode(
            creds.credentials if creds else "",
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "type"]},
        )
        if payload["type"] != "access":
            raise ValueError()
        with SessionLocal() as db:
            user = db.get(User, payload["sub"])
            if user is None:
                raise ValueError()
            db.expunge(user)
            return user
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "auth_required")


def room_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    """Validate every access JWT; an admitted match member needs no SQL lookup."""
    from .services.matches import matches

    try:
        payload = jwt.decode(
            creds.credentials if creds else "",
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "type"]},
        )
        if payload["type"] != "access":
            raise ValueError()
        cached = matches.cached_user(payload["sub"])
        if cached is not None:
            return cached
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "auth_required") from None
    return current_user(creds)


def teacher(user: Annotated[User, Depends(current_user)]):
    if user.role != "teacher":
        raise HTTPException(403, "teacher_required")
    return user


def issue_credential(db, user_id, kind="refresh"):
    expiry = now() + (
        timedelta(days=30) if kind == "refresh" else timedelta(seconds=30)
    )
    raw = (
        jwt.encode(
            {
                "sub": user_id,
                "type": "refresh",
                "jti": secrets.token_hex(24),
                "iat": now(),
                "exp": expiry,
            },
            settings.jwt_secret,
            algorithm="HS256",
        )
        if kind == "refresh"
        else secrets.token_urlsafe(48)
    )
    db.execute(delete(Credential).where(Credential.expires_at < now()))
    db.add(Credential(id=digest(raw), user_id=user_id, kind=kind, expires_at=expiry))
    return raw


def safe_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in settings.origins:
        raise HTTPException(403, "origin_denied")


def rate_limit(db, key, limit=30, seconds=60):
    expiry = now() + timedelta(seconds=seconds)
    stmt = insert(RateBucket).values(key=key[:200], count=1, expires_at=expiry)
    stmt = stmt.on_conflict_do_update(
        index_elements=[RateBucket.key],
        set_={
            "count": case(
                (RateBucket.expires_at < now(), 1), else_=RateBucket.count + 1
            ),
            "expires_at": case(
                (RateBucket.expires_at < now(), expiry), else_=RateBucket.expires_at
            ),
        },
    ).returning(RateBucket.count)
    count = db.execute(stmt).scalar_one()
    db.commit()
    if count > limit:
        raise HTTPException(
            429, "too_many_requests", headers={"Retry-After": str(seconds)}
        )


def public_user(user):
    return {
        "id": user.id,
        "public_id": user.public_id,
        "name": user.name,
        "avatar": user.avatar,
        "role": user.role,
        "is_guest": user.email.endswith("@guest.studyous.invalid"),
        "character": user.character,
        "character_revision": user.character_revision,
    }
