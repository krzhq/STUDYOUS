import jwt
import math
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Credential, User, now
from ..schemas import Login, ProfileIn, Register
from ..security import (
    DUMMY_HASH,
    access_token,
    current_user,
    digest,
    hasher,
    issue_credential,
    public_user,
    rate_limit,
    safe_origin,
    verify,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def session_response(user, response, raw, expiry):
    expiry = expiry.astimezone(timezone.utc)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        "studyous_refresh",
        raw,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max(0, math.ceil((expiry - now()).total_seconds())),
        expires=expiry,
        path="/api/auth",
    )
    return {"access_token": access_token(user), "user": public_user(user)}


def tokens(db, user, response):
    raw = issue_credential(db, user.id)
    db.commit()
    expiry = datetime.fromtimestamp(jwt.decode(raw, settings.jwt_secret, algorithms=["HS256"])["exp"], timezone.utc)
    return session_response(user, response, raw, expiry)


@router.post("/register", status_code=201, dependencies=[Depends(safe_origin)])
def register(
    data: Register,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"register:{request.client.host}", 10, 3600)
    user = User(
        email=str(data.email).lower(),
        name=data.name,
        password_hash=hasher.hash(data.password),
        role=data.role,
        avatar=data.name[0].upper(),
        timezone=data.timezone,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "email_exists")
    return tokens(db, user, response)


@router.post("/login", dependencies=[Depends(safe_origin)])
def login(
    data: Login,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"login:{request.client.host}", 20, 300)
    user = db.scalar(select(User).where(User.email == str(data.email).lower()))
    valid = verify(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, "invalid_credentials")
    return tokens(db, user, response)


@router.post("/refresh", dependencies=[Depends(safe_origin)])
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
):
    raw = request.cookies.get("studyous_refresh", "")
    try:
        payload = jwt.decode(
            raw,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "type", "jti"]},
        )
        if payload["type"] != "refresh":
            raise ValueError()
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "auth_required")
    cred = db.scalar(
        select(Credential)
        .where(
            Credential.id == digest(raw),
            Credential.kind == "refresh",
            Credential.expires_at > now(),
        )
    )
    if not cred or cred.user_id != payload["sub"]:
        raise HTTPException(401, "auth_required")
    user = db.get(User, cred.user_id)
    if user is None:
        raise HTTPException(401, "auth_required")
    # A stable, revocable 30-day session survives suspended/lost HTTP responses
    # and concurrent tabs. Only short-lived access JWTs are reissued here.
    return session_response(user, response, raw, cred.expires_at)


@router.post("/logout", dependencies=[Depends(safe_origin)])
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
):
    db.execute(
        delete(Credential).where(
            Credential.id == digest(request.cookies.get("studyous_refresh", ""))
        )
    )
    db.commit()
    response.delete_cookie(
        "studyous_refresh",
        path="/api/auth",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )
    return {"ok": True}


@router.post("/restore", dependencies=[Depends(safe_origin)])
def restore(
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    # Recover a browser-discarded cookie while its access token is still valid.
    rate_limit(db, f"restore:{user.id}", 10, 3600)
    return tokens(db, user, response)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {**public_user(user), "email": user.email, "timezone": user.timezone}


@router.patch("/me")
def update_me(
    data: ProfileIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    user = db.get(User, user.id)
    if user is None:
        raise HTTPException(401, "auth_required")
    user.name = data.name
    db.commit()
    from ..services.matches import matches

    matches.update_user(public_user(user))
    return public_user(user)


@router.post("/socket-ticket")
def ticket(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    rate_limit(db, f"ticket:{user.id}", 40)
    raw = issue_credential(db, user.id, "socket")
    db.commit()
    return {"ticket": raw}
