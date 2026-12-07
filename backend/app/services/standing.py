"""Authoritative island movement: clients send keys, never coordinates/answers."""

import math
from datetime import datetime, timedelta

from fastapi import HTTPException

from ..models import now

WIDTH, HEIGHT = 960, 600
ISLANDS = [(0.23, 0.28), (0.77, 0.28), (0.23, 0.70), (0.77, 0.70)]
JUMP_SECONDS = 0.85
INPUT_TIMEOUT = 1.25  # Allow hosted DB/network latency; key-up still stops immediately.


def hop_target(x, y, dx, dy):
    """Choose an adjacent island from direction only; clients cannot supply a target."""
    length = math.hypot(dx, dy)
    if length < 0.18:
        return None
    current = surface(x, y)
    candidates = []
    for index, (ix, iy) in enumerate([*ISLANDS, (0.5, 0.5)]):
        island = index if index < 4 else -1
        tx, ty = ix * WIDTH, iy * HEIGHT
        distance = math.hypot(tx - x, ty - y)
        if island == current or not 1 < distance <= 430:
            continue
        alignment = ((tx - x) * dx + (ty - y) * dy) / (distance * length)
        if alignment >= 0.5:
            candidates.append((alignment, -distance, tx, ty))
    return max(candidates)[2:] if candidates else None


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


def simulate_players(room, players):
    if room.mode != "standing" or room.status != "question":
        return False
    deadline = room.question_started + timedelta(
        seconds=room.questions[room.question_index]["seconds"]
    )
    at = min(now(), deadline)
    for player in players:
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
                target = (
                    hop_target(state["x"], state["y"], state["dx"], state["dy"])
                    if state.get("assist")
                    else None
                )
                if state.get("assist"):
                    # Flicking away from every reachable island hops in place.
                    target = target or (state["x"], state["y"])
                    state["hop"] = {
                        "from": [state["x"], state["y"]],
                        "to": list(target),
                    }
            dx, dy = state["dx"], state["dy"]
            length = max(1, math.hypot(dx, dy))
            speed = 300 if state.get("jump_start") else 180
            previous_x, previous_y = state["x"], state["y"]
            if state.get("hop") and state.get("jump_start"):
                progress = min(
                    1,
                    (
                        moment - datetime.fromisoformat(state["jump_start"])
                    ).total_seconds()
                    / JUMP_SECONDS,
                )
                start, target = state["hop"]["from"], state["hop"]["to"]
                state["x"] = start[0] + (target[0] - start[0]) * progress
                state["y"] = start[1] + (target[1] - start[1]) * progress
            else:
                state["x"] += dx / length * speed * step
                state["y"] += dy / length * speed * step
                if (
                    state.get("assist")
                    and not state.get("jump_start")
                    and surface(state["x"], state["y"]) is None
                ):
                    state["x"], state["y"] = previous_x, previous_y
            ground = surface(state["x"], state["y"])
            if (
                state.get("jump_start")
                and (
                    moment - datetime.fromisoformat(state["jump_start"])
                ).total_seconds()
                >= JUMP_SECONDS
            ):
                state["jump_start"] = None
                state.pop("hop", None)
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


def apply_controls(room, player, data, source, *, received_at=None):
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
        assist=data.assist,
    )
    state["jump_request"] = bool(state.get("jump_request") or data.jump)
    player.motion = state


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
    hop = state.get("hop") if state.get("jump_start") else None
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
        "vx": (hop["to"][0] - hop["from"][0]) / JUMP_SECONDS
        if hop
        else state.get("dx", 0) / length * speed
        if moving
        else 0,
        "vy": (hop["to"][1] - hop["from"][1]) / JUMP_SECONDS
        if hop
        else state.get("dy", 0) / length * speed
        if moving
        else 0,
    }


def point(player, fallback):
    return (
        {"x": player.motion["x"] / WIDTH, "y": player.motion["y"] / HEIGHT}
        if player.motion
        else fallback
    )
