from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..characters import CATALOG, CharacterUpdate
from ..database import get_db
from ..models import Friendship, User
from ..security import current_user, public_user, rate_limit
from ..services.matches import matches
from ..services.realtime import hub
from ..services.rooms import broadcast_presence

router = APIRouter(prefix="/api/characters", tags=["characters"])


@router.get("/catalog")
def catalog():
    return CATALOG


@router.get("/me")
def own_character(user: User = Depends(current_user)):
    return {"character": user.character, "character_revision": user.character_revision}


@router.put("/me")
def save_character(
    data: CharacterUpdate,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"character:{user.id}", 20)
    user = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(401, "auth_required")
    if data.character_revision != user.character_revision:
        raise HTTPException(409, "character_conflict")
    user.character = data.character.model_dump()
    user.character_revision += 1
    db.commit()
    friends = db.scalars(
        select(Friendship).where(
            (Friendship.low_id == user.id) | (Friendship.high_id == user.id),
            Friendship.status == "accepted",
        )
    ).all()
    recipients = [
        user.id,
        *[f.high_id if f.low_id == user.id else f.low_id for f in friends],
    ]
    user_id = user.id
    event = {"type": "character", "user": public_user(user)}
    result = {
        "character": user.character,
        "character_revision": user.character_revision,
    }
    db.close()
    matches.update_user(event["user"])
    background.add_task(hub.send, recipients, event)
    background.add_task(broadcast_presence, user_id)
    return result
