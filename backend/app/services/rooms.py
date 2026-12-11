import math
from fractions import Fraction

from fastapi import HTTPException
from sqlalchemy import select

from ..models import Player, Room, now
from ..security import public_user
from . import standing
from .realtime import hub, publish

ROUND_ANIMATION_SECONDS = 6
ISLANDS = [(0.23, 0.36), (0.77, 0.36), (0.23, 0.72), (0.77, 0.72)]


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
        # HP first; equal-HP/correct players are ordered by measured server
        # response time. Exact fractions avoid rounded-average ties.
        return (
            -player.health_units,
            -player.correct_count,
            Fraction(player.response_ms, max(1, player.correct_count)),
        )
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
        "y": center[1] + ((player.slot // 5) % 6 - 2.5) * 0.029,
    }


def build_views(room, user_ids, rows, answers, messages, host, title):
    by_id = {u.id: u for _, u in rows}
    players, ranks = ranked_players(room, [p for p, _ in rows])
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
                "response_avg_ms": p.response_ms / p.correct_count
                if p.correct_count
                else None,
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
        "host": public_user(host),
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


def resolve_state(room, players, answers):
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


def advance_state(room, players):
    if room.finish_after_reveal or room.question_index + 1 >= len(room.questions):
        return True
    if room.status == "lobby":
        for p in players:
            p.health_units = len(room.questions)
            p.alive = True
    room.question_index += 1
    room.status = "question"
    room.question_started = now()
    if room.mode == "standing":
        for p in players:
            p.motion = standing.spawn(p, room.question_started, room.question_index)
    room.resolved_at = None
    room.round_outcome = {}
    room.finish_after_reveal = False
    room.revision += 1
    return False


def presence_events(user_id):
    from .matches import matches

    return matches.presence_events(user_id)


async def broadcast_presence(user_id):
    await publish(presence_events(user_id))
