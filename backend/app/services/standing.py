"""RAM-only walking and automatic island transfers; clients send directions."""

import math
from datetime import datetime, timedelta

from fastapi import HTTPException

from ..models import now

WIDTH, HEIGHT = 960, 600
ISLANDS = [(0.23, 0.36), (0.77, 0.36), (0.23, 0.72), (0.77, 0.72)]
JUMP_SECONDS = 0.65
INPUT_TIMEOUT = 1.25
WALK_SPEED = 180


def center(island):
    x, y = ISLANDS[island] if island >= 0 else (0.5, 0.5)
    return x * WIDTH, y * HEIGHT


def surface(x, y):
    for island in range(-1, 4):
        cx, cy = center(island)
        rx, ry = (126, 60) if island == -1 else (112, 52)
        if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
            return island
    return None


def edge_target(island, x, y, dx, dy):
    if island >= 0:
        return -1  # Answer islands connect ONLY through the shared center.
    length = math.hypot(dx, dy)
    if length < 0.05:
        return None
    candidates = []
    for target in range(4):
        tx, ty = center(target)
        distance = math.hypot(tx - x, ty - y)
        alignment = ((tx - x) * dx + (ty - y) * dy) / max(1, distance * length)
        if alignment > 0.25:
            candidates.append((-alignment, distance, target))
    return min(candidates)[2] if candidates else None


def spawn(player, at, round_index):
    return {
        "x": WIDTH * (0.5 + ((player.slot % 5) - 2) * 0.031),
        "y": HEIGHT * (0.5 + ((player.slot // 5) % 6 - 2.5) * 0.029),
        "dx": 0,
        "dy": 0,
        "time": at.isoformat(),
        "input_at": at.isoformat(),
        "jump_start": None,
        "fall_start": None,
        "choice": None,
        "choice_since": None,
        "round": round_index,
        "seq": -1,
    }


def land(state, moment):
    hop = state.pop("hop")
    state["x"], state["y"] = hop["to"]
    state["island"] = hop["island"]
    state["jump_start"] = None
    state["choice"] = hop["island"] if hop["island"] >= 0 else None
    state["choice_since"] = moment.isoformat() if state["choice"] is not None else None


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
        # Old checkpoints cannot resurrect manual jumps or off-map falls.
        if not state.get("hop") and surface(state["x"], state["y"]) is None:
            state = spawn(player, at, room.question_index)
        state["fall_start"] = None
        previous = datetime.fromisoformat(state["time"])
        dt = max(0, min(1.0, (at - previous).total_seconds()))
        elapsed = 0.0
        while elapsed < dt:
            step = min(0.02, dt - elapsed)
            moment = at - timedelta(seconds=dt - elapsed - step)
            elapsed += step
            if (
                moment - datetime.fromisoformat(state["input_at"])
            ).total_seconds() > INPUT_TIMEOUT:
                state["dx"] = state["dy"] = 0
            if state.get("hop"):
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
                if progress >= 1:
                    land(state, moment)
                continue
            state["jump_start"] = None
            island = surface(state["x"], state["y"])
            state["island"] = island
            dx, dy = state["dx"], state["dy"]
            length = max(1, math.hypot(dx, dy))
            x = state["x"] + dx / length * WALK_SPEED * step
            y = state["y"] + dy / length * WALK_SPEED * step
            if surface(x, y) == island:
                state["x"], state["y"] = x, y
            else:
                target = edge_target(island, state["x"], state["y"], dx, dy)
                if target is not None:
                    state["jump_start"] = moment.isoformat()
                    state["hop"] = {
                        "from": [state["x"], state["y"]],
                        "to": list(center(target)),
                        "island": target,
                    }
            choice = island if island is not None and island >= 0 else None
            if choice != state.get("choice"):
                state["choice_since"] = (
                    moment.isoformat() if choice is not None else None
                )
            state["choice"] = choice
        # Transfers committed before the signal cannot count as midair misses.
        if at >= deadline and state.get("hop"):
            land(state, deadline)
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
    )
    # Legacy jump/assist fields are ignored, including forged Space requests.
    player.motion = state


def render_motion(player, at=None):
    state = player.motion or {}
    at = at or now()
    hop = state.get("hop")
    progress = (
        max(
            0,
            min(
                1,
                (at - datetime.fromisoformat(state["jump_start"])).total_seconds()
                / JUMP_SECONDS,
            ),
        )
        if hop
        else 0
    )
    length = max(1, math.hypot(state.get("dx", 0), state.get("dy", 0)))
    moving = (
        state.get("input_at")
        and (at - datetime.fromisoformat(state["input_at"])).total_seconds()
        <= INPUT_TIMEOUT
    )
    return {
        "airborne": bool(hop),
        "height": 4 * 65 * progress * (1 - progress),
        "falling": False,
        "fall_progress": 0,
        "vx": (hop["to"][0] - hop["from"][0]) / JUMP_SECONDS
        if hop
        else state.get("dx", 0) / length * WALK_SPEED
        if moving
        else 0,
        "vy": (hop["to"][1] - hop["from"][1]) / JUMP_SECONDS
        if hop
        else state.get("dy", 0) / length * WALK_SPEED
        if moving
        else 0,
    }


def point(player, fallback):
    return (
        {"x": player.motion["x"] / WIDTH, "y": player.motion["y"] / HEIGHT}
        if player.motion
        else fallback
    )
