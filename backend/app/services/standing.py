"""Authoritative island movement: clients send keys, never coordinates/answers."""

import math
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select

from ..models import Player, now

WIDTH, HEIGHT = 960, 600
ISLANDS = [(0.23, 0.28), (0.77, 0.28), (0.23, 0.70), (0.77, 0.70)]
JUMP_SECONDS = 0.85
INPUT_TIMEOUT = 1.25  # Allow hosted DB/network latency; key-up still stops immediately.


def surface(x, y):
    for index, (ix, iy) in enumerate(ISLANDS):
        if ((x - ix * WIDTH) / 112) ** 2 + ((y - iy * HEIGHT) / 52) ** 2 <= 1:
            return index
    if ((x - WIDTH / 2) / 126) ** 2 + ((y - HEIGHT / 2) / 60) ** 2 <= 1:
        return -1
    return None


def spawn(player, at, round_index):
    return {
        "x": WIDTH * (0.5 + ((player.slot % 5) - 2) * 0.031),
        "y": HEIGHT * (0.5 + ((player.slot // 5) % 5 - 2) * 0.029),
        "dx": 0,
        "dy": 0,
        "time": at.isoformat(),
        "input_at": at.isoformat(),
        "jump_start": None,
        "fall_start": None,
        "jump_request": False,
        "choice": None,
        "choice_since": None,
        "round": round_index,
        "seq": -1,
    }


def simulate(db, room):
    if room.mode != "standing" or room.status != "question":
        return False
    deadline = room.question_started + timedelta(
        seconds=room.questions[room.question_index]["seconds"]
    )
    at = min(now(), deadline)
    for player in db.scalars(select(Player).where(Player.room_id == room.id)):
        if not player.alive:
            continue
        state = dict(
            player.motion or spawn(player, room.question_started, room.question_index)
        )
        if state.get("round") != room.question_index:
            state = spawn(player, room.question_started, room.question_index)
        previous = datetime.fromisoformat(state["time"])
        dt = max(0, min(1.0, (at - previous).total_seconds()))
        if dt <= 0:
            continue
        elapsed = 0.0
        while elapsed < dt:
            step = min(0.02, dt - elapsed)
            moment = at - timedelta(seconds=dt - elapsed - step)
            elapsed += step
            if state.get("fall_start"):
                if (
                    moment - datetime.fromisoformat(state["fall_start"])
                ).total_seconds() >= 1.1:
                    state = spawn(player, moment, room.question_index)
                continue
            if (
                moment - datetime.fromisoformat(state["input_at"])
            ).total_seconds() > INPUT_TIMEOUT:
                state["dx"] = state["dy"] = 0
            if (
                state.pop("jump_request", False)
                and not state.get("jump_start")
                and surface(state["x"], state["y"]) is not None
            ):
                state["jump_start"] = moment.isoformat()
            dx, dy = state["dx"], state["dy"]
            length = max(1, math.hypot(dx, dy))
            speed = 300 if state.get("jump_start") else 180
            state["x"] += dx / length * speed * step
            state["y"] += dy / length * speed * step
            ground = surface(state["x"], state["y"])
            if (
                state.get("jump_start")
                and (
                    moment - datetime.fromisoformat(state["jump_start"])
                ).total_seconds()
                >= JUMP_SECONDS
            ):
                state["jump_start"] = None
            if not state.get("jump_start") and ground is None:
                state["fall_start"] = moment.isoformat()
            choice = (
                ground
                if ground is not None
                and ground >= 0
                and not state.get("jump_start")
                and not state.get("fall_start")
                else None
            )
            if choice != state.get("choice"):
                state["choice_since"] = (
                    moment.isoformat() if choice is not None else None
                )
            state["choice"] = choice
        state["time"] = at.isoformat()
        player.motion = state
    return True


def controls(db, room, player, data, source, *, commit=True, received_at=None):
    if (
        room.mode != "standing"
        or room.status != "question"
        or room.question_index != data.question_index
    ):
        raise HTTPException(409, "question_closed")
    if not player or not player.alive:
        raise HTTPException(403, "player_eliminated")
    state = dict(player.motion or spawn(player, now(), room.question_index))
    if state.get("source") == source and data.seq <= state.get("seq", -1):
        return
    state.update(
        dx=data.dx,
        dy=data.dy,
        input_at=(received_at or now()).isoformat(),
        seq=data.seq,
        source=source,
    )
    state["jump_request"] = bool(state.get("jump_request") or data.jump)
    player.motion = state
    if commit:
        db.commit()


def render_motion(player, at=None):
    state = player.motion or {}
    at = at or now()
    progress = (
        max(
            0,
            min(
                1,
                (at - datetime.fromisoformat(state["jump_start"])).total_seconds()
                / JUMP_SECONDS,
            ),
        )
        if state.get("jump_start")
        else 0
    )
    length = max(1, math.hypot(state.get("dx", 0), state.get("dy", 0)))
    speed = 300 if state.get("jump_start") else 180
    moving = (
        not state.get("fall_start")
        and state.get("input_at")
        and (at - datetime.fromisoformat(state["input_at"])).total_seconds()
        <= INPUT_TIMEOUT
    )
    return {
        "airborne": bool(state.get("jump_start")),
        "height": 4 * 80 * progress * (1 - progress),
        "falling": bool(state.get("fall_start")),
        "fall_progress": min(
            1,
            max(
                0,
                (at - datetime.fromisoformat(state["fall_start"])).total_seconds()
                / 0.9,
            ),
        )
        if state.get("fall_start")
        else 0,
        "vx": state.get("dx", 0) / length * speed if moving else 0,
        "vy": state.get("dy", 0) / length * speed if moving else 0,
    }


def point(player, fallback):
    return (
        {"x": player.motion["x"] / WIDTH, "y": player.motion["y"] / HEIGHT}
        if player.motion
        else fallback
    )
