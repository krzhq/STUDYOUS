"""Coalesce authenticated key states; persist physics only on the server tick."""

from dataclasses import dataclass, replace
from datetime import datetime
from threading import Lock

from ..models import now
from ..schemas import MovementIn


@dataclass(frozen=True)
class Input:
    user_id: str
    source: str
    data: MovementIn
    received_at: datetime
    version: int
    jump_version: int | None


class InputMailbox:
    def __init__(self):
        self._lock = Lock()
        self._pending = {}  # At most one pending state per authenticated user.
        self._version = 0

    def submit(self, user_id, source, data):
        at = now()
        with self._lock:
            old = self._pending.get(user_id)
            same = (
                old
                and old.source == source
                and old.data.room_id == data.room_id
                and old.data.question_index == data.question_index
            )
            if same and data.seq <= old.data.seq:
                return
            self._version += 1
            jump_version = (
                self._version if data.jump else old.jump_version if same else None
            )
            # A quick assisted flick may end before the next physics tick.
            # Preserve its takeoff direction together with the queued jump.
            if (
                same
                and old.jump_version is not None
                and old.data.assist
                and not data.jump
            ):
                data = data.model_copy(
                    update={"dx": old.data.dx, "dy": old.data.dy, "assist": True}
                )
            self._pending[user_id] = Input(
                user_id,
                source,
                data.model_copy(update={"jump": jump_version is not None}),
                at,
                self._version,
                jump_version,
            )

    def for_room(self, room_id):
        at = now()
        with self._lock:
            for uid, item in list(self._pending.items()):
                if (at - item.received_at).total_seconds() > 2:
                    del self._pending[uid]
            return [
                item for item in self._pending.values() if item.data.room_id == room_id
            ]

    def acknowledge(self, items):
        with self._lock:
            for item in items:
                current = self._pending.get(item.user_id)
                if not current or current.source != item.source:
                    continue
                if current.version == item.version:
                    del self._pending[item.user_id]
                elif (
                    item.jump_version is not None
                    and current.jump_version == item.jump_version
                ):
                    self._pending[item.user_id] = replace(
                        current,
                        jump_version=None,
                        data=current.data.model_copy(update={"jump": False}),
                    )

    def disconnect(self, user_id, source):
        with self._lock:
            item = self._pending.get(user_id)
            if item and item.source == source:
                del self._pending[user_id]


inputs = InputMailbox()
