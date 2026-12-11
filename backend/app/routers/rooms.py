import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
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
from ..security import rate_limit, room_user, teacher
from ..services.answer_order import randomize_question
from ..services.matches import matches, plain
from ..services.realtime import hub, publish
from ..services.rooms import (
    member_room,
)

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


@router.get("/code/{code}")
def lookup_code(code: str, db: Session = Depends(get_db, scope="function")):
    room = db.scalar(select(Room).where(Room.code == code))
    if not room:
        raise HTTPException(404, "room_not_found")
    return {"code": room.code}


def prepare_response(db, room, user_id, notify=True):
    state = matches.mount(db, room)
    db.commit()
    db.close()
    with matches.lock:
        return state.views([user_id])[user_id], matches.events(state) if notify else []


@router.get("")
def list_rooms(
    user: User = Depends(room_user), db: Session = Depends(get_db, scope="function")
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
    questions = [dict(q, options=list(q["options"])) for q in game.questions]
    # Older AI-generated games were saved with every correct option at index 0.
    # Shuffle those once per room; newer generated sets already carry the flag.
    if game.presentation_id:
        questions = [
            q if q.get("answer_order_randomized") else randomize_question(q)
            for q in questions
        ]
    if mode == "standing" and any(
        len(o.split()) > 7 for q in questions for o in q["options"]
    ):
        raise HTTPException(422, "island_answers_too_long")
    room = Room(
        code=code, host_id=user.id, game_id=game.id, questions=questions, mode=mode
    )
    db.add(room)
    db.commit()
    return prepare_response(db, room, user.id, notify=False)[0]


@router.post("/join")
def join(
    data: JoinIn,
    background: BackgroundTasks,
    user: User = Depends(room_user),
    db: Session = Depends(get_db, scope="function"),
):
    with matches.admission(data.code):
        with matches.lock:
            live = next(
                (s for s in matches.rooms.values() if s.room.code == data.code), None
            )
            if live and live.room.status != "lobby":
                if user.id in live.players or user.id == live.room.host_id:
                    live.departed.discard(user.id)
                    result, events = live.views([user.id])[user.id], matches.events(live)
                    background.add_task(publish, events)
                    return result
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
            if room.status == "finished":
                raise HTTPException(409, "game_started")
            count = db.scalar(
                select(func.count())
                .select_from(Player)
                .where(Player.room_id == room.id)
            )
            if count >= (100 if room.mode == "quiz" else 30):
                raise HTTPException(409, "room_full")
            used_slots = set(db.scalars(select(Player.slot).where(Player.room_id == room.id)).all())
            db.add(
                Player(
                    room_id=room.id,
                    user_id=user.id,
                    slot=next(i for i in range(100) if i not in used_slots),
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
        player = db.scalar(select(Player).where(Player.room_id == room.id, Player.user_id == user.id))
        joined_player = plain(player) if player else None
        joined_user = plain(db.get(User, user.id))
        with matches.lock:
            live = matches.rooms.get(room.id)
            if live:
                live.departed.discard(user.id)
                if user.id != room.host_id and user.id not in live.players:
                    if live.replay:
                        joined_player.score = joined_player.correct_count = joined_player.response_ms = 0
                        joined_player.alive = True
                        joined_player.health_units = len(live.room.questions)
                        joined_player.eliminated_round = None
                        joined_player.motion = {}
                    live.players[user.id] = joined_player
                    live.users[user.id] = joined_user
                    live.room.revision += 1
        result, events = prepare_response(db, room, user.id)
        background.add_task(publish, events)
        return result


@router.get("/{room_id}")
def get_room(
    room_id: str,
    background: BackgroundTasks,
    user: User = Depends(room_user),
    db: Session = Depends(get_db, scope="function"),
):
    result = matches.view(room_id, user.id)
    if result is not None:
        with matches.lock:
            matches.rooms[room_id].departed.discard(user.id)
        return result
    room = member_room(db, room_id, user)
    result, events = prepare_response(db, room, user.id)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/next")
def next_question(
    room_id: str,
    background: BackgroundTasks,
    user: User = Depends(teacher),
    db: Session = Depends(get_db, scope="function"),
):
    with matches.lock:
        loaded = matches.member(room_id, user.id, host=True) is not None
    if not loaded:
        room = member_room(db, room_id, user, host=True)
        matches.mount(db, room)
    db.close()
    result, events = matches.next(room_id, user.id)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/answer")
def answer(
    room_id: str,
    data: AnswerIn,
    background: BackgroundTasks,
    user: User = Depends(room_user),
    db: Session = Depends(get_db, scope="function"),
):
    with matches.lock:
        loaded = matches.member(room_id, user.id) is not None
    if not loaded:
        room = member_room(db, room_id, user)
        matches.mount(db, room)
    db.close()
    result, events = matches.answer(room_id, user.id, data)
    background.add_task(publish, events)
    if result is None:
        return JSONResponse(
            {"detail": "question_closed"}, status_code=409, background=background
        )
    return result


@router.post("/{room_id}/control/{action}")
def control(room_id: str, action: str, background: BackgroundTasks,
            user: User = Depends(teacher), db: Session = Depends(get_db, scope="function")):
    if action not in ("finish", "restart"):
        raise HTTPException(404, "not_found")
    if matches.view(room_id, user.id) is None:
        matches.mount(db, member_room(db, room_id, user, host=True))
    db.close()
    result, events = matches.control(room_id, user.id, action)
    background.add_task(publish, events)
    return result


@router.post("/{room_id}/leave")
def leave(room_id: str, user: User = Depends(room_user)):
    with matches.lock:
        state = matches.member(room_id, user.id)
        if state:
            state.departed.add(user.id)
    return {"ok": True}


@router.post("/{room_id}/messages")
def message(
    room_id: str,
    data: MessageIn,
    background: BackgroundTasks,
    user: User = Depends(room_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"chat:{user.id}", 20)
    room = member_room(db, room_id, user, lock=True)
    if not data.body.strip():
        raise HTTPException(422, "empty_message")
    item = Message(room_id=room.id, user_id=user.id, body=data.body.strip())
    db.add(item)
    room.revision += 1
    db.commit()
    state = matches.mount(db, room)
    entry, author = plain(item), plain(db.get(User, user.id))
    db.close()
    with matches.lock:
        if not any(m.id == entry.id for m, _ in state.messages):
            state.messages.append((entry, author))
            state.messages = state.messages[-80:]
            state.room.revision += 1
            if state.room.status == "finished":
                matches.checkpoint(state)
        events = matches.events(state)
    background.add_task(publish, events)
    return {"ok": True}


@router.post("/{room_id}/invite")
def invite(
    room_id: str,
    data: InviteIn,
    background: BackgroundTasks,
    user: User = Depends(room_user),
    db: Session = Depends(get_db, scope="function"),
):
    rate_limit(db, f"invite:{user.id}", 30)
    room = member_room(db, room_id, user, lock=True)
    with matches.lock:
        state = matches.rooms.get(room_id)
        if (state.room.status if state else room.status) != "lobby":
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
