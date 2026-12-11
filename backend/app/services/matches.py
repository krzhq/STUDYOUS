"""Authoritative live matches. No database or Storage I/O in tick/input/views.

Hydration is explicit (create/join/reconnect); immutable boundary checkpoints are
written by a separate worker. A single process owns all active matches.
"""

import asyncio
import logging
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from threading import RLock
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from ..database import SessionLocal, run_db
from ..models import Answer, Game, GameResult, Message, Player, Room, User, now, uid
from . import standing
from .inputs import inputs
from .realtime import hub
from .rooms import (
    ROUND_ANIMATION_SECONDS,
    advance_state,
    build_views,
    position,
    ranked_players,
    resolve_state,
)
from .study import award

log = logging.getLogger("studyous.matches")


def plain(row):
    return SimpleNamespace(
        **deepcopy({c.key: getattr(row, c.key) for c in row.__table__.columns})
    )


@dataclass
class Match:
    room: SimpleNamespace
    players: dict
    users: dict
    answers: dict
    messages: list
    title: str
    touched: datetime = field(default_factory=now)
    saved_revision: int = -1
    departed: set = field(default_factory=set)
    replay: bool = False

    def views(self, user_ids):
        current = [
            a for (_, q), a in self.answers.items() if q == self.room.question_index
        ]
        return build_views(
            self.room,
            set(user_ids),
            [(p, self.users[p.user_id]) for p in self.players.values()],
            current,
            list(reversed(self.messages[-80:])),
            self.users[self.room.host_id],
            self.title,
        )


class Matches:
    def __init__(self):
        self.lock = RLock()  # Held only for RAM operations, never across I/O.
        self.rooms = {}
        self.pending = {}  # Latest immutable checkpoint per room, including all answers.
        self.retry_at = {}
        self.saving = False
        self.admissions = {}

    @contextmanager
    def admission(self, code):
        with self.lock:
            self.admissions[code] = self.admissions.get(code, 0) + 1
        try:
            yield
        finally:
            with self.lock:
                self.admissions[code] -= 1
                if not self.admissions[code]:
                    del self.admissions[code]

    def update_user(self, values):
        with self.lock:
            for state in self.rooms.values():
                if values["id"] in state.users:
                    for key, value in values.items():
                        setattr(state.users[values["id"]], key, deepcopy(value))

    def cached_user(self, user_id):
        with self.lock:
            for state in self.rooms.values():
                if user_id in state.users:
                    return deepcopy(state.users[user_id])

    def mount(self, db, room):
        # Never replace a running match with an older SQL checkpoint.
        with self.lock:
            existing = self.rooms.get(room.id)
            if existing and existing.room.status != "lobby":
                return existing
        rows = db.execute(
            select(Player, User)
            .join(User, Player.user_id == User.id)
            .where(Player.room_id == room.id)
        ).all()
        users = {u.id: plain(u) for _, u in rows}
        host = db.get(User, room.host_id)
        users[host.id] = plain(host)
        answers = db.scalars(select(Answer).where(Answer.room_id == room.id)).all()
        messages = db.execute(
            select(Message, User)
            .join(User, Message.user_id == User.id)
            .where(Message.room_id == room.id)
            .order_by(Message.created_at.desc())
            .limit(80)
        ).all()
        state = Match(
            plain(room),
            {p.user_id: plain(p) for p, _ in rows},
            users,
            {(a.user_id, a.question_index): plain(a) for a in answers},
            [(plain(m), plain(u)) for m, u in reversed(messages)],
            db.get(Game, room.game_id).title,
            saved_revision=room.revision,
        )
        with self.lock:
            existing = self.rooms.get(room.id)
            if existing and (
                existing.room.status != "lobby"
                or existing.room.revision > room.revision
            ):
                return existing
            # After a process restart, replay an interrupted question fairly.
            if not existing and state.room.status == "question":
                state.room.question_started = now()
                state.room.revision += 1
                state.answers = {
                    k: a
                    for k, a in state.answers.items()
                    if k[1] != state.room.question_index
                }
                if state.room.mode == "standing":
                    for p in state.players.values():
                        p.motion = standing.spawn(
                            p, state.room.question_started, state.room.question_index
                        )
            self.rooms[room.id] = state
            return state

    def member(self, room_id, user_id, host=False):
        state = self.rooms.get(room_id)
        if not state:
            return None
        if (host and state.room.host_id != user_id) or (
            state.room.host_id != user_id and user_id not in state.players
        ):
            raise HTTPException(404, "not_found")
        state.touched = now()
        return state

    def view(self, room_id, user_id):
        with self.lock:
            state = self.member(room_id, user_id)
            return deepcopy(state.views([user_id])[user_id]) if state else None

    def events(self, state):
        recipients = [
            u for u in [state.room.host_id, *state.players] if hub.connections.get(u)
        ]
        views = state.views(recipients) if recipients else {}
        return [([u], {"type": "room", "room": views[u]}) for u in recipients]

    def presence_events(self, user_id):
        with self.lock:
            return [
                event
                for state in self.rooms.values()
                if user_id == state.room.host_id or user_id in state.players
                for event in self.events(state)
            ]

    def active_ids(self):
        with self.lock:
            at = now()
            for rid, state in list(self.rooms.items()):
                age = (at - state.touched).total_seconds()
                if (
                    state.room.status == "finished"
                    and age > 1800
                    and state.saved_revision >= state.room.revision
                ) or (state.room.status == "lobby" and age > 172800):
                    del self.rooms[rid]
            return [
                rid
                for rid, s in self.rooms.items()
                if s.room.status == "question"
                or (s.room.status == "reveal" and s.room.mode != "quiz")
            ]

    def checkpoint(self, state):
        self.pending[state.room.id] = deepcopy(state)

    def resolve(self, state):
        room = state.room
        if room.status != "question":
            return
        if room.mode == "standing":
            standing.simulate_players(room, state.players.values())
            for p in state.players.values():
                if p.motion.get("hop"):
                    standing.land(p.motion, now())
                choice = p.motion.get("choice")
                if (
                    p.alive
                    and choice is not None
                    and not p.motion.get("jump_start")
                    and not p.motion.get("fall_start")
                ):
                    arrived = datetime.fromisoformat(p.motion["choice_since"])
                    elapsed = max(0, (arrived - room.question_started).total_seconds())
                    q = room.questions[room.question_index]
                    state.answers[p.user_id, room.question_index] = SimpleNamespace(
                        id=uid(),
                        room_id=room.id,
                        user_id=p.user_id,
                        question_index=room.question_index,
                        choice=choice,
                        points=round(500 + 500 * max(0, 1 - elapsed / q["seconds"]))
                        if choice == q["correct"]
                        else 0,
                        created_at=arrived,
                    )
        resolve_state(
            room,
            list(state.players.values()),
            [a for (_, q), a in state.answers.items() if q == room.question_index],
        )
        self.checkpoint(state)

    def advance(self, state):
        if advance_state(state.room, list(state.players.values())):
            state.room.status = "finished"
            state.room.revision += 1
        state.touched = now()
        self.checkpoint(state)

    def next(self, room_id, user_id):
        with self.lock:
            state = self.member(room_id, user_id, host=True)
            if state is None:
                raise HTTPException(404, "not_found")
            room = state.room
            if room.status == "question":
                self.resolve(state)
            elif room.status in ("lobby", "reveal"):
                if room.status == "lobby" and self.admissions.get(room.code):
                    raise HTTPException(409, "lobby_updating")
                if not state.players:
                    raise HTTPException(409, "no_players")
                if (
                    room.mode != "quiz"
                    and room.status == "lobby"
                    and len(state.players) < 2
                ):
                    raise HTTPException(409, "need_two_players")
                if (
                    room.mode != "quiz"
                    and room.status == "reveal"
                    and (now() - room.resolved_at).total_seconds() < 4
                ):
                    raise HTTPException(409, "round_transition")
                self.advance(state)
            return deepcopy(state.views([user_id])[user_id]), self.events(state)

    def control(self, room_id, user_id, action):
        with self.lock:
            state = self.member(room_id, user_id, host=True)
            if state is None:
                raise HTTPException(404, "not_found")
            room = state.room
            if action == "finish":
                if room.status == "question":
                    self.resolve(state)
                room.status = "finished"
                room.result_reason = "teacher_finished"
            else:
                if room.status != "finished":
                    raise HTTPException(409, "game_started")
                state.players = {u: p for u, p in state.players.items() if u not in state.departed}
                state.answers = {}
                inputs.acknowledge(inputs.for_room(room_id))
                state.replay = True
                room.status = "lobby"
                room.question_index = -1
                room.question_started = room.resolved_at = None
                room.finish_after_reveal = False
                room.result_reason = ""
                room.round_outcome = {}
                for p in state.players.values():
                    p.score = p.correct_count = p.response_ms = 0
                    p.alive = True
                    p.health_units = len(room.questions)
                    p.eliminated_round = None
                    p.motion = {}
                if len(state.players) >= (1 if room.mode == "quiz" else 2):
                    self.advance(state)
            room.revision += 1
            self.checkpoint(state)
            return deepcopy(state.views([user_id])[user_id]), self.events(state)

    def answer(self, room_id, user_id, data):
        with self.lock:
            state = self.member(room_id, user_id)
            if state is None:
                raise HTTPException(404, "not_found")
            room = state.room
            if room.mode == "standing":
                raise HTTPException(409, "standing_movement_required")
            player = state.players.get(user_id)
            if not player:
                raise HTTPException(403, "student_required")
            if not player.alive:
                raise HTTPException(403, "player_eliminated")
            if room.status != "question" or room.question_index != data.question_index:
                raise HTTPException(409, "question_closed")
            q = room.questions[room.question_index]
            elapsed = (now() - room.question_started).total_seconds()
            if elapsed >= q["seconds"]:
                self.resolve(state)
                return None, self.events(state)
            key = (user_id, room.question_index)
            if key in state.answers:
                raise HTTPException(409, "already_answered")
            state.answers[key] = SimpleNamespace(
                id=uid(),
                room_id=room.id,
                user_id=user_id,
                question_index=room.question_index,
                choice=data.choice,
                points=round(500 + 500 * max(0, 1 - elapsed / q["seconds"]))
                if data.choice == q["correct"]
                else 0,
                created_at=now(),
            )
            room.revision += 1
            if room.mode == "quiz" and sum(
                qi == room.question_index for _, qi in state.answers
            ) >= len(state.players):
                self.resolve(state)
            return deepcopy(state.views([user_id])[user_id]), self.events(state)

    def tick(self, room_id):
        with self.lock:
            state = self.rooms.get(room_id)
            if not state:
                return []
            room = state.room
            before = room.revision
            pending = inputs.for_room(room_id)
            if room.mode == "standing" and room.status == "question":
                deadline = (
                    room.question_started.timestamp()
                    + room.questions[room.question_index]["seconds"]
                )
                for item in pending:
                    if item.received_at.timestamp() <= deadline:
                        try:
                            standing.apply_controls(
                                room,
                                state.players.get(item.user_id),
                                item.data,
                                item.source,
                                received_at=item.received_at,
                            )
                        except HTTPException:
                            pass
            inputs.acknowledge(pending)
            moved = standing.simulate_players(room, state.players.values())
            if (
                room.status == "question"
                and (now() - room.question_started).total_seconds()
                >= room.questions[room.question_index]["seconds"]
            ):
                self.resolve(state)
            elif (
                room.status == "reveal"
                and room.mode != "quiz"
                and (now() - room.resolved_at).total_seconds()
                >= ROUND_ANIMATION_SECONDS
            ):
                self.advance(state)
            if room.revision != before:
                return self.events(state)
            if not moved:
                return []
            return [
                (
                    [room.host_id, *state.players],
                    {
                        "type": "motion",
                        "room_id": room.id,
                        "question_index": room.question_index,
                        "server_now": now().isoformat(),
                        "players": [
                            {
                                "id": p.user_id,
                                "position": standing.point(
                                    p, position(room, p, len(state.players))
                                ),
                                "choice": p.motion.get("choice"),
                                "motion": standing.render_motion(p),
                            }
                            for p in state.players.values()
                        ],
                    },
                )
            ]

    def take_checkpoint(self):
        with self.lock:
            for rid, state in list(self.pending.items()):
                if self.retry_at.get(rid, 0) <= now().timestamp():
                    self.saving = True
                    return self.pending.pop(rid)

    async def persistence_worker(self):
        while True:
            state = self.take_checkpoint()
            if state is None:
                await asyncio.sleep(0.2)
                continue
            try:
                await run_db(save_checkpoint, state)
            except asyncio.CancelledError:
                with self.lock:
                    newer = self.pending.get(state.room.id)
                    if not newer or newer.room.revision < state.room.revision:
                        self.pending[state.room.id] = state
                raise
            except Exception:
                log.exception(
                    "Match checkpoint deferred: room=%s revision=%s",
                    state.room.id,
                    state.room.revision,
                )
                with self.lock:
                    newer = self.pending.get(state.room.id)
                    if not newer or newer.room.revision < state.room.revision:
                        self.pending[state.room.id] = state
                    self.retry_at[state.room.id] = now().timestamp() + 5
            else:
                with self.lock:
                    current = self.rooms.get(state.room.id)
                    if current:
                        current.saved_revision = max(
                            current.saved_revision, state.room.revision
                        )
                    self.retry_at.pop(state.room.id, None)
            finally:
                with self.lock:
                    self.saving = False


def save_checkpoint(state):
    """Only boundary snapshots enter SQL; retries are idempotent."""
    room = state.room
    with SessionLocal() as db:
        values = {
            k: deepcopy(getattr(room, k))
            for k in (
                "revision",
                "status",
                "question_index",
                "question_started",
                "resolved_at",
                "round_outcome",
                "finish_after_reveal",
                "result_reason",
            )
        }
        applied = db.scalar(
            update(Room)
            .where(Room.id == room.id, Room.revision <= room.revision)
            .values(**values)
            .returning(Room.id)
        )
        if applied is None:
            db.rollback()
            return
        if state.replay:
            db.execute(delete(Answer).where(Answer.room_id == room.id))
            db.execute(delete(Player).where(Player.room_id == room.id, Player.user_id.not_in(list(state.players))))
        for p in state.players.values():
            db.execute(
                update(Player)
                .where(Player.id == p.id)
                .values(
                    **{
                        k: deepcopy(getattr(p, k))
                        for k in (
                            "score",
                            "alive",
                            "health_units",
                            "correct_count",
                            "response_ms",
                            "eliminated_round",
                            "motion",
                        )
                    }
                )
            )
        for a in state.answers.values():
            data = vars(a).copy()
            db.execute(
                insert(Answer)
                .values(**data)
                .on_conflict_do_update(
                    index_elements=["room_id", "user_id", "question_index"],
                    set_={k: data[k] for k in ("choice", "points", "created_at")},
                )
            )
        if room.status == "finished":
            players, ranks = ranked_players(room, list(state.players.values()))
            for p in players:
                award(db, p.user_id, "first_game")
                earned = (
                    p.score > 0
                    if room.mode == "quiz"
                    else p.alive and p.correct_count > 0
                )
                if ranks[p.user_id] == 1 and earned:
                    award(db, p.user_id, "quiz_winner")
                    if room.mode in ("spike", "standing"):
                        award(
                            db,
                            p.user_id,
                            "spike_survivor"
                            if room.mode == "spike"
                            else "island_survivor",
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
                    .on_conflict_do_update(
                        index_elements=["room_id", "user_id"],
                        set_={"rank": ranks[p.user_id], "health_units": p.health_units,
                              "correct_count": p.correct_count, "response_ms": p.response_ms,
                              "score": p.score, "created_at": now()},
                    )
                )
        db.commit()


matches = Matches()
