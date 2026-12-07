import io
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import SessionLocal, get_db, run_db
from ..models import (
    Friendship,
    Invitation,
    Room,
    StudySegment,
    StudySession,
    User,
    now,
    uid,
)
from ..schemas import FriendIn
from ..security import current_user, public_user, rate_limit
from ..services.media import media_storage
from ..services.realtime import hub
from ..services.study import elapsed

router = APIRouter(prefix="/api", tags=["social"])


def friendships(db, user_id):
    return db.scalars(
        select(Friendship).where(
            or_(Friendship.low_id == user_id, Friendship.high_id == user_id)
        )
    ).all()


@router.get("/friends")
def friends(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    result = []
    for f in friendships(db, user.id):
        other = db.get(User, f.high_id if f.low_id == user.id else f.low_id)
        session = db.scalar(
            select(StudySession).where(
                StudySession.user_id == other.id, StudySession.status == "running"
            )
        )
        studying = bool(
            session
            and (not session.duration or elapsed(session) < session.duration * 1000)
        )
        result.append(
            {
                **public_user(other),
                "friendship_id": f.id,
                "status": f.status,
                "incoming": f.sender_id != user.id,
                "studying": studying,
                "online": bool(hub.connections.get(other.id)),
            }
        )
    return result


@router.post("/friends", status_code=201)
def request_friend(
    data: FriendIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"friend:{user.id}", 30, 3600)
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    other = db.scalar(select(User).where(User.public_id == data.public_id.upper()))
    if not other:
        raise HTTPException(404, "user_not_found")
    if other.id == user.id:
        raise HTTPException(400, "cannot_add_self")
    low, high = sorted([user.id, other.id])
    if db.scalar(
        select(Friendship).where(Friendship.low_id == low, Friendship.high_id == high)
    ):
        raise HTTPException(409, "friend_exists")
    db.add(Friendship(low_id=low, high_id=high, sender_id=user.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "friend_exists")
    recipient = other.id
    db.close()
    background.add_task(hub.send, [recipient], {"type": "friends"})
    return {"ok": True}


@router.post("/friends/{friendship_id}/accept")
def accept(
    friendship_id: str,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    f = db.get(Friendship, friendship_id)
    if not f or user.id not in (f.low_id, f.high_id) or f.sender_id == user.id:
        raise HTTPException(404, "not_found")
    f.status = "accepted"
    db.commit()
    recipients = [f.low_id, f.high_id]
    db.close()
    background.add_task(hub.send, recipients, {"type": "friends"})
    return {"ok": True}


@router.delete("/friends/{friendship_id}")
def remove(
    friendship_id: str,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    f = db.get(Friendship, friendship_id)
    if not f or user.id not in (f.low_id, f.high_id):
        raise HTTPException(404, "not_found")
    ids = [f.low_id, f.high_id]
    db.delete(f)
    db.commit()
    db.close()
    background.add_task(hub.send, ids, {"type": "friends"})
    return {"ok": True}


@router.get("/invitations")
def invitations(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    rows = db.execute(
        select(Invitation, Room, User)
        .join(Room, Invitation.room_id == Room.id)
        .join(User, User.id == func.coalesce(Invitation.sender_id, Room.host_id))
        .where(
            Invitation.user_id == user.id,
            Invitation.status == "pending",
            Room.status == "lobby",
            Room.created_at > now() - timedelta(days=2),
        )
    ).all()
    return [
        {"id": i.id, "room_id": r.id, "code": r.code, "host": u.name}
        for i, r, u in rows
    ]


@router.delete("/invitations/{invitation_id}")
def decline(
    invitation_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    invite = db.get(Invitation, invitation_id)
    if not invite or invite.user_id != user.id:
        raise HTTPException(404, "not_found")
    invite.status = "declined"
    db.commit()
    return {"ok": True}


@router.get("/leaderboard")
def leaderboard(
    scope: str = "global",
    period: str = "week",
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    if scope not in ("global", "friends") or period not in (
        "day",
        "week",
        "month",
        "year",
    ):
        raise HTTPException(422, "invalid_period")
    tz = ZoneInfo(user.timezone)
    today = now().astimezone(tz).date()
    start_date = (
        today
        if period == "day"
        else today - timedelta(days=6)
        if period == "week"
        else today.replace(day=1)
        if period == "month"
        else today.replace(month=1, day=1)
    )
    start = datetime.combine(start_date, time.min, tz)
    ids = None
    if scope == "friends":
        ids = [user.id] + [
            f.high_id if f.low_id == user.id else f.low_id
            for f in friendships(db, user.id)
            if f.status == "accepted"
        ]
    query = (
        select(
            StudySegment.user_id,
            func.sum(
                func.extract(
                    "epoch", StudySegment.end - func.greatest(StudySegment.start, start)
                )
            ),
        )
        .where(StudySegment.end > start)
        .group_by(StudySegment.user_id)
    )
    if ids:
        query = query.where(StudySegment.user_id.in_(ids))
    totals = {uid: float(seconds) for uid, seconds in db.execute(query)}
    running_query = select(StudySession).where(StudySession.status == "running")
    if ids:
        running_query = running_query.where(StudySession.user_id.in_(ids))
    for s in db.scalars(running_query):
        end = s.started_at + timedelta(milliseconds=elapsed(s) - s.elapsed_ms)
        totals[s.user_id] = totals.get(s.user_id, 0) + max(
            0, (end - max(s.started_at, start)).total_seconds()
        )
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    top = [
        {
            **public_user(db.get(User, user_id)),
            "seconds": round(seconds),
            "rank": index + 1,
        }
        for index, (user_id, seconds) in enumerate(ranked[:100])
        if seconds >= 1
    ]
    own = next(
        (
            {"rank": i + 1, "seconds": round(s)}
            for i, (uid, s) in enumerate(ranked)
            if uid == user.id
        ),
        None,
    )
    return {"entries": top, "own": own}


def avatar_limit(user_id):
    with SessionLocal() as db:
        rate_limit(db, f"avatar:{user_id}", 10, 3600)


def encode_avatar(data):
    try:
        Image.MAX_IMAGE_PIXELS = 16000000
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > 16000000:
            raise ValueError()
        image = image.convert("RGB")
        image.thumbnail((256, 256))
        output = io.BytesIO()
        image.save(output, "JPEG", quality=88)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "invalid_image")
    return output.getvalue()


def save_avatar_url(user_id, avatar_url):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            raise HTTPException(401, "auth_required")
        user.avatar = avatar_url
        db.commit()
        from ..services.matches import matches

        matches.update_user(public_user(user))
        return public_user(user)


@router.post("/profile/avatar")
async def avatar(file: UploadFile = File(...), user: User = Depends(current_user)):
    await run_db(avatar_limit, user.id)
    data = await file.read(3 * 1024 * 1024 + 1)
    await file.close()
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(413, "file_too_large")
    encoded = await run_db(encode_avatar, data)
    avatar_url = await media_storage.save(
        "avatars/" + uid() + ".jpg", encoded, "image/jpeg"
    )
    return await run_db(save_avatar_url, user.id, avatar_url)
