import asyncio
from collections import defaultdict


class Hub:
    def __init__(self):
        self.connections = defaultdict(set)
        self.outboxes = {}
        self.senders = {}

    def dispatch(self, events):
        """Physics never awaits a slow network peer. Coalesce queued motion."""
        for user_ids, payload in events:
            for user_id in set(user_ids):
                for ws in list(self.connections.get(user_id, ())):
                    queue = self.outboxes.setdefault(ws, [])
                    # Keep the latest coordinates for each room, preserving
                    # round/result messages ahead of the following motion.
                    if payload["type"] == "motion":
                        queue[:] = [
                            p
                            for p in queue
                            if not (
                                p["type"] == "motion"
                                and p["room_id"] == payload["room_id"]
                            )
                        ]
                    queue.append(payload)
                    if len(queue) > 8:
                        del queue[:-8]
                    if ws not in self.senders:
                        self.senders[ws] = asyncio.create_task(self.drain(ws))

    async def drain(self, ws):
        try:
            while self.outboxes.get(ws):
                payload = self.outboxes[ws].pop(0)
                await asyncio.wait_for(ws.send_json(payload), 3)
        except Exception:
            for connections in self.connections.values():
                connections.discard(ws)
        finally:
            self.outboxes.pop(ws, None)
            self.senders.pop(ws, None)

    async def stop_senders(self):
        tasks = list(self.senders.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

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
