import logging
import math
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeout

from ..database import SessionLocal, run_db
from ..models import Answer, Game, GameResult, Message, Player, Room, User, now
from ..security import public_user
from . import standing
from .realtime import hub, publish
from .study import award

ROUND_ANIMATION_SECONDS = 6
ISLANDS = [(0.23, 0.28), (0.77, 0.28), (0.23, 0.70), (0.77, 0.70)]


def member_room(db, room_id, user, host=False, lock=False):
    query = select(Room).where(Room.id == room_id)
    if lock:
        query = query.with_for_update()
    room = db.scalar(query)
    if not room or (host and room.host_id != user.id):
        raise HTTPException(404, "not_found")
    if room.host_id != user.id and not db.scalar(
        select(Player).where(Player.room_id == room.id, Player.user_id == user.id)
    ):
        raise HTTPException(404, "not_found")
    return room


def ranking_key(room, player):
    if room.mode == "spike":
        return (-player.health_units, -player.correct_count, player.response_ms)
    if room.mode == "standing":
        return (
            -int(player.alive),
            -(
                player.eliminated_round
                if player.eliminated_round is not None
                else len(room.questions)
            ),
            -player.correct_count,
            player.response_ms,
        )
    return (-player.score,)


def ranked_players(room, players):
    ordered = sorted(players, key=lambda p: (*ranking_key(room, p), p.slot, p.id))
    ranks = {}
    previous, rank = None, 0
    for index, player in enumerate(ordered):
        key = ranking_key(room, player)
        if key != previous:
            rank = index + 1
        ranks[player.user_id] = rank
        previous = key
    return ordered, ranks


def position(room, player, count, choice=None):
    if room.mode == "spike":
        angle = -math.pi / 2 + 2 * math.pi * player.slot / max(1, count)
        return {
            "x": round(0.5 + math.cos(angle) * 0.34, 5),
            "y": round(0.5 + math.sin(angle) * 0.30, 5),
        }
    center = ISLANDS[choice] if choice is not None else (0.5, 0.50)
    # Stable server-assigned slots, independent of scores and connection order.
    return {
        "x": center[0] + ((player.slot % 5) - 2) * 0.031,
        "y": center[1] + ((player.slot // 5) % 5 - 2) * 0.029,
    }


def snapshots(db, room, user_ids):
    """Read common room state once, then personalize without further SQL."""
    user_ids = set(user_ids)
    rows = db.execute(
        select(Player, User)
        .join(User, Player.user_id == User.id)
        .where(Player.room_id == room.id)
    ).all()
    by_id = {u.id: u for _, u in rows}
    players, ranks = ranked_players(room, [p for p, _ in rows])
    answers = db.scalars(
        select(Answer).where(
            Answer.room_id == room.id, Answer.question_index == room.question_index
        )
    ).all()
    by_answer = {a.user_id: a for a in answers}
    question = None
    if room.question_index >= 0:
        source = room.questions[room.question_index]
        question = {
            "text": source["text"],
            "options": source["options"],
            "seconds": source["seconds"],
        }
        if room.status in ("reveal", "finished"):
            question.update(
                correct=source["correct"], explanation=source.get("explanation", "")
            )
    messages = db.execute(
        select(Message, User)
        .join(User, Message.user_id == User.id)
        .where(Message.room_id == room.id)
        .order_by(Message.created_at.desc())
        .limit(80)
    ).all()
    roster = []
    for p in players:
        a = by_answer.get(p.user_id)
        roster.append(
            {
                **public_user(by_id[p.user_id]),
                "score": p.score,
                "slot": p.slot,
                "skin": p.slot % 7 + 1,
                "palette": p.slot // 7,
                "alive": p.alive,
                "hp": p.health_units * 100 / max(1, len(room.questions)),
                "health_units": p.health_units,
                "health_max": len(room.questions),
                "correct_count": p.correct_count,
                "response_ms": p.response_ms,
                "eliminated_round": p.eliminated_round,
                "rank": ranks[p.user_id],
                "connected": bool(hub.connections.get(p.user_id)),
                "choice": (
                    p.motion.get("choice")
                    if room.status == "question"
                    else a.choice
                    if a
                    else None
                )
                if room.mode == "standing"
                else None,
                "movement_started": a.created_at.isoformat() if a else None,
                "motion": standing.render_motion(p)
                if room.mode == "standing"
                else None,
                "position": standing.point(p, position(room, p, len(players)))
                if room.mode == "standing" and p.motion
                else position(
                    room,
                    p,
                    len(players),
                    a.choice if a and room.mode == "standing" else None,
                ),
                "spawn_position": position(room, p, len(players)),
            }
        )
    common = {
        "id": room.id,
        "code": room.code,
        "host_id": room.host_id,
        "host": public_user(db.get(User, room.host_id)),
        "mode": room.mode,
        "revision": room.revision,
        "status": room.status,
        "question_index": room.question_index,
        "question_count": len(room.questions),
        "question": question,
        "question_started": room.question_started.isoformat()
        if room.question_started
        else None,
        "resolved_at": room.resolved_at.isoformat() if room.resolved_at else None,
        "round_outcome": room.round_outcome,
        "finish_after_reveal": room.finish_after_reveal,
        "result_reason": room.result_reason,
        "animation_seconds": ROUND_ANIMATION_SECONDS,
        "server_now": now().isoformat(),
        "answered": len(answers),
        "eligible_count": sum(
            p.alive or p.eliminated_round == room.question_index for p in players
        ),
        "players": roster,
        "winners": [p.user_id for p in players if ranks[p.user_id] == 1]
        if room.status == "finished"
        else [],
        "messages": [
            {
                "id": m.id,
                "name": u.name,
                "body": m.body,
                "created_at": m.created_at.isoformat(),
            }
            for m, u in reversed(messages)
        ],
    }
    title = db.get(Game, room.game_id).title if room.host_id in user_ids else ""
    choices = (
        {p.user_id: p.motion.get("choice") for p in players}
        if room.mode == "standing" and room.status == "question"
        else {uid: answer.choice for uid, answer in by_answer.items()}
    )
    return {
        uid: {
            **common,
            "title": title if uid == room.host_id else "",
            "own_answer": choices.get(uid),
        }
        for uid in user_ids
    }


def snapshot(db, room, user_id):
    return snapshots(db, room, [user_id])[user_id]


def finish_room(db, room):
    players = db.scalars(select(Player).where(Player.room_id == room.id)).all()
    players, ranks = ranked_players(room, players)
    room.status = "finished"
    room.revision += 1
    for p in players:
        award(db, p.user_id, "first_game")
        earned_win = (
            p.score > 0 if room.mode == "quiz" else p.alive and p.correct_count > 0
        )
        if ranks[p.user_id] == 1 and earned_win:
            award(db, p.user_id, "quiz_winner")
            if room.mode in ("spike", "standing"):
                award(
                    db,
                    p.user_id,
                    "spike_survivor" if room.mode == "spike" else "island_survivor",
                )
        db.execute(
            insert(GameResult)
            .values(
                room_id=room.id,
                user_id=p.user_id,
                mode=room.mode,
                rank=ranks[p.user_id],
                health_units=p.health_units,
                correct_count=p.correct_count,
                response_ms=p.response_ms,
                score=p.score,
            )
            .on_conflict_do_nothing(index_elements=["room_id", "user_id"])
        )


def reveal(db, room):
    if room.status != "question":
        return
    if room.mode == "standing":
        standing.simulate(db, room)
        db.execute(
            delete(Answer).where(
                Answer.room_id == room.id, Answer.question_index == room.question_index
            )
        )
        question = room.questions[room.question_index]
        for player in db.scalars(
            select(Player).where(Player.room_id == room.id, Player.alive == True)
        ):
            choice = player.motion.get("choice")
            if (
                choice is not None
                and not player.motion.get("jump_start")
                and not player.motion.get("fall_start")
            ):
                arrived = datetime.fromisoformat(player.motion["choice_since"])
                elapsed = max(0, (arrived - room.question_started).total_seconds())
                db.add(
                    Answer(
                        room_id=room.id,
                        user_id=player.user_id,
                        question_index=room.question_index,
                        choice=choice,
                        points=round(
                            500 + 500 * max(0, 1 - elapsed / question["seconds"])
                        )
                        if choice == question["correct"]
                        else 0,
                        created_at=arrived,
                    )
                )
        db.flush()
    answers = db.scalars(
        select(Answer).where(
            Answer.room_id == room.id, Answer.question_index == room.question_index
        )
    ).all()
    players = db.scalars(select(Player).where(Player.room_id == room.id)).all()
    by_answer = {a.user_id: a for a in answers}
    correct = room.questions[room.question_index]["correct"]
    eligible = [p for p in players if p.alive]
    correct_ids = {a.user_id for a in answers if a.choice == correct}
    replay = room.mode == "standing" and not any(
        p.user_id in correct_ids for p in eligible
    )
    outcome = {}
    for p in eligible:
        a = by_answer.get(p.user_id)
        success = p.user_id in correct_ids
        before = p.health_units
        if not replay:
            if a:
                p.score += a.points
            if success:
                p.correct_count += 1
                p.response_ms += max(
                    0,
                    round(
                        (a.created_at - room.question_started).total_seconds() * 1000
                    ),
                )
            elif room.mode == "spike":
                # N units = 100 HP. One wrong answer costs exactly one unit.
                p.health_units = max(0, p.health_units - 1)
                p.alive = p.health_units > 0
            elif room.mode == "standing":
                p.alive = False
                p.health_units = 0
            if not p.alive:
                p.eliminated_round = room.question_index
        outcome[p.user_id] = {
            "correct": success,
            "choice": a.choice if a else None,
            "hp_before_units": before,
            "hp_after_units": p.health_units,
            "eliminated": not p.alive,
            "fall": room.mode == "standing" and not success,
            "blocked": room.mode == "spike" and success,
        }
    survivors = sum(p.alive for p in players)
    exhausted = room.question_index + 1 >= len(room.questions)
    room.round_outcome = {
        "players": outcome,
        "replay": replay,
        "correct": correct,
        "survivors": survivors,
    }
    room.resolved_at = now()
    room.status = "reveal"
    room.revision += 1
    if room.mode != "quiz":
        room.finish_after_reveal = exhausted or (not replay and survivors <= 1)
        room.result_reason = (
            "all_wrong_final"
            if replay and exhausted
            else "last_survivor"
            if not replay and survivors == 1
            else "simultaneous_elimination"
            if survivors == 0
            else "questions_complete"
            if exhausted
            else ""
        )
    db.commit()


def advance(db, room):
    if room.finish_after_reveal or room.question_index + 1 >= len(room.questions):
        finish_room(db, room)
    else:
        if room.status == "lobby":
            for p in db.scalars(select(Player).where(Player.room_id == room.id)):
                p.health_units = len(room.questions)
                p.alive = True
        room.question_index += 1
        room.status = "question"
        room.question_started = now()
        if room.mode == "standing":
            for p in db.scalars(select(Player).where(Player.room_id == room.id)):
                p.motion = standing.spawn(p, room.question_started, room.question_index)
        room.resolved_at = None
        room.round_outcome = {}
        room.finish_after_reveal = False
        room.revision += 1
    db.commit()


def tick_room(db, room):
    moved = standing.simulate(db, room)
    room.motion_changed = moved
    if (
        room.status == "question"
        and (now() - room.question_started).total_seconds()
        >= room.questions[room.question_index]["seconds"]
    ):
        reveal(db, room)
        return True
    if (
        room.mode != "quiz"
        and room.status == "reveal"
        and room.resolved_at
        and (now() - room.resolved_at).total_seconds() >= ROUND_ANIMATION_SECONDS
    ):
        advance(db, room)
        return True
    if moved:
        db.commit()
    return False


def motion_events(db, room):
    players = db.scalars(select(Player).where(Player.room_id == room.id)).all()
    return [
        (
            [room.host_id, *(p.user_id for p in players)],
            {
                "type": "motion",
                "room_id": room.id,
                "question_index": room.question_index,
                "server_now": now().isoformat(),
                "players": [
                    {
                        "id": p.user_id,
                        "position": standing.point(p, position(room, p, len(players))),
                        "choice": p.motion.get("choice"),
                        "motion": standing.render_motion(p),
                    }
                    for p in players
                ],
            },
        )
    ]


def room_bundle(db, room, extra_ids=()):
    ids = [
        room.host_id,
        *db.scalars(select(Player.user_id).where(Player.room_id == room.id)).all(),
    ]
    recipients = {uid for uid in ids if hub.connections.get(uid)}
    audience = recipients | set(extra_ids)
    views = snapshots(db, room, audience) if audience else {}
    return views, [([uid], {"type": "room", "room": views[uid]}) for uid in recipients]


def room_events(db, room):
    return room_bundle(db, room)[1]


def presence_events(user_id):
    events = []
    with SessionLocal() as db:
        room_ids = select(Player.room_id).where(Player.user_id == user_id)
        for room in db.scalars(
            select(Room).where(
                ((Room.host_id == user_id) | Room.id.in_(room_ids)),
                Room.status != "finished",
            )
        ):
            events.extend(room_events(db, room))
    return events


async def broadcast_presence(user_id):
    try:
        events = await run_db(presence_events, user_id)
    except (DatabaseTimeout, OperationalError):
        logging.getLogger("studyous.database").warning(
            "Presence refresh postponed: database unavailable"
        )
        return
    await publish(events)
