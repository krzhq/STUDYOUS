import asyncio
from collections import defaultdict


class Hub:
    def __init__(self):
        self.connections = defaultdict(set)
        self.clock_wakeup = None

    async def send(self, user_ids, payload):
        async def one(ws):
            try:
                await asyncio.wait_for(ws.send_json(payload), 3)
            except Exception:  # noqa: BLE001 -- a failed socket must not stop other recipients
                for connections in self.connections.values():
                    connections.discard(ws)

        await asyncio.gather(
            *(
                one(ws)
                for user_id in set(user_ids)
                for ws in list(self.connections[user_id])
            )
        )


hub = Hub()


async def publish(events):
    """Send plain payloads after the caller has released every DB connection."""
    await asyncio.gather(*(hub.send(user_ids, payload) for user_ids, payload in events))


async def wake_clock():
    if hub.clock_wakeup is not None:
        hub.clock_wakeup.set()
