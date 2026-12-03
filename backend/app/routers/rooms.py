import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Answer,
    Friendship,
    Game,
    Invitation,
    Message,
    Player,
    Room,
    User,
    now,
)
from ..schemas import AnswerIn, InviteIn, JoinIn, MessageIn, RoomIn
from ..security import current_user, rate_limit, teacher
from ..services.realtime import hub, publish, wake_clock
from ..services.rooms import (
    advance,
    member_room,
    reveal,
    room_bundle,
    room_events,
    snapshot,
    tick_room,
)

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def prepare_response(db, room, user_id, notify=True):
    """Materialize JSON and release the transaction before any socket I/O."""
    if notify:
        views, events = room_bundle(db, room, [user_id])
        result = views[user_id]
    else:
        result, events = snapshot(db, room, user_id), []
    db.commit()
    db.close()
    return result, events


@router.get("")
def list_rooms(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    player_ids = select(Player.room_id).where(Player.user_id == user.id)
    rooms = db.scalars(
        select(Room)
        .where((Room.host_id == user.id) | Room.id.in_(player_ids))
        .order_by(Room.created_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": r.id,
            "code": r.code,
            "status": r.status,
            "mode": r.mode,
            "host_id": r.host_id,
            "title": db.get(Game, r.game_id).title if user.id == r.host_id else "",
        }
        for r in rooms
    ]


@router.post("", status_code=201)
def create(
    data: RoomIn,
    user: User = Depends(teacher),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"room:{user.id}", 10, 3600)
    game = db.get(Game, data.game_id)
    if not game or game.user_id != user.id:
        raise HTTPException(404, "not_found")
    while True:
        code = str(secrets.randbelow(900000) + 100000)
        if not db.scalar(select(Room.id).where(Room.code == code)):
            break
    mode = data.mode or game.mode
    if mode == "standing" and any(
        len(o.split()) > 7 for q in game.questions for o in q["options"]
    ):
        raise HTTPException(422, "island_answers_too_long")
    room = Room(
        code=code, host_id=user.id, game_id=game.id, questions=game.questions, mode=mode
    )
    db.add(room)
    db.commit()
    return snapshot(db, room, user.id)


@router.post("/join")
def join(
    data: JoinIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"join:{user.id}", 20)
    room = db.scalar(select(Room).where(Room.code == data.code).with_for_update())
    if not room or room.created_at < now() - timedelta(days=2):
        raise HTTPException(404, "room_not_found")
    existing = db.scalar(
        select(Player).where(Player.room_id == room.id, Player.user_id == user.id)
    )
    if room.host_id != user.id and not existing:
        if user.role != "student":
            raise HTTPException(403, "student_required")
        if room.status != "lobby":
            raise HTTPException(409, "game_started")
        count = db.scalar(
            select(func.count()).select_from(Player).where(Player.room_id == room.id)
        )
        if db.scalar(
            select(func.count()).select_from(Player).where(Player.room_id == room.id)
        ) >= (100 if room.mode == "quiz" else 24):
            raise HTTPException(409, "room_full")
        db.add(
            Player(
                room_id=room.id,
                user_id=user.id,
                slot=count,
                health_units=len(room.questions),
            )
        )
        room.revision += 1
    for invite in db.scalars(
        select(Invitation).where(
            Invitation.room_id == room.id, Invitation.user_id == user.id
        )
    ):
        invite.status = "accepted"
    db.commit()
    result, events = prepare_response(db, room, user.id)
    background.add_task(publish, events)
    return result


@router.get("/{room_id}")
def get_room(
    room_id: str,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    room = member_room(db, room_id, user, lock=True)
    changed = tick_room(db, room)
    result, events = prepare_response(db, room, user.id, notify=changed)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/next")
def next_question(
    room_id: str,
    background: BackgroundTasks,
    user: User = Depends(teacher),
    db: Session = Depends(get_db, scope="function"),
):
    room = member_room(db, room_id, user, host=True, lock=True)
    if room.status == "question":
        if (
            room.mode != "quiz"
            and (now() - room.question_started).total_seconds()
            < room.questions[room.question_index]["seconds"]
        ):
            raise HTTPException(409, "round_in_progress")
        reveal(db, room)
    elif room.status in ("lobby", "reveal"):
        if not db.scalar(select(Player.id).where(Player.room_id == room.id)):
            raise HTTPException(409, "no_players")
        if room.mode != "quiz" and room.status == "lobby":
            if (
                db.scalar(
                    select(func.count())
                    .select_from(Player)
                    .where(Player.room_id == room.id)
                )
                < 2
            ):
                raise HTTPException(409, "need_two_players")
        if (
            room.mode != "quiz"
            and room.status == "reveal"
            and (now() - room.resolved_at).total_seconds() < 4
        ):
            raise HTTPException(409, "round_transition")
        advance(db, room)
    result, events = prepare_response(db, room, user.id)
    background.add_task(wake_clock)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/answer")
def answer(
    room_id: str,
    data: AnswerIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    room = member_room(db, room_id, user, lock=True)
    if room.mode == "standing":
        raise HTTPException(409, "standing_movement_required")
    player = db.scalar(
        select(Player).where(Player.room_id == room.id, Player.user_id == user.id)
    )
    if not player:
        raise HTTPException(403, "student_required")
    if not player.alive:
        raise HTTPException(403, "player_eliminated")
    if room.status != "question" or room.question_index != data.question_index:
        raise HTTPException(409, "question_closed")
    question = room.questions[room.question_index]
    elapsed = (now() - room.question_started).total_seconds()
    if elapsed >= question["seconds"]:
        reveal(db, room)
        _, events = prepare_response(db, room, user.id)
        background.add_task(publish, events)
        return JSONResponse(
            {"detail": "question_closed"}, status_code=409, background=background
        )
    if db.scalar(
        select(Answer.id).where(
            Answer.room_id == room.id,
            Answer.user_id == user.id,
            Answer.question_index == room.question_index,
        )
    ):
        raise HTTPException(409, "already_answered")
    points = (
        round(500 + 500 * max(0, 1 - elapsed / question["seconds"]))
        if data.choice == question["correct"]
        else 0
    )
    db.add(
        Answer(
            room_id=room.id,
            user_id=user.id,
            question_index=room.question_index,
            choice=data.choice,
            points=points,
        )
    )
    db.flush()
    room.revision += 1
    answered = db.scalar(
        select(func.count())
        .select_from(Answer)
        .where(Answer.room_id == room.id, Answer.question_index == room.question_index)
    )
    count = db.scalar(
        select(func.count()).select_from(Player).where(Player.room_id == room.id)
    )
    if answered >= count and room.mode == "quiz":
        reveal(db, room)
    db.commit()
    result, events = prepare_response(db, room, user.id)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/messages")
def message(
    room_id: str,
    data: MessageIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"chat:{user.id}", 20)
    room = member_room(db, room_id, user, lock=True)
    if not data.body.strip():
        raise HTTPException(422, "empty_message")
    db.add(Message(room_id=room.id, user_id=user.id, body=data.body.strip()))
    room.revision += 1
    db.commit()
    events = room_events(db, room)
    db.close()
    background.add_task(publish, events)
    return {"ok": True}


@router.post("/{room_id}/invite")
def invite(
    room_id: str,
    data: InviteIn,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"invite:{user.id}", 30)
    room = member_room(db, room_id, user, lock=True)
    if room.status != "lobby":
        raise HTTPException(409, "game_started")
    low, high = sorted([user.id, data.user_id])
    if not db.scalar(
        select(Friendship).where(
            Friendship.low_id == low,
            Friendship.high_id == high,
            Friendship.status == "accepted",
        )
    ):
        raise HTTPException(403, "friend_required")
    existing = db.scalar(
        select(Invitation).where(
            Invitation.room_id == room.id, Invitation.user_id == data.user_id
        )
    )
    if not existing:
        target = db.get(User, data.user_id)
        if not target or target.role != "student":
            raise HTTPException(403, "student_required")
        db.add(Invitation(room_id=room.id, user_id=data.user_id, sender_id=user.id))
    elif existing.status == "declined":
        existing.status = "pending"
        existing.sender_id = user.id
    db.commit()
    db.close()
    background.add_task(hub.send, [data.user_id], {"type": "invitation"})
    return {"ok": True}
