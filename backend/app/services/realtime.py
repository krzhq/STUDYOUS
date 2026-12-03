import asyncio
from collections import defaultdict


class Hub:
    def __init__(self):
        self.connections = defaultdict(set)

    async def send(self, user_ids, payload):
        async def one(ws):
            try:
                await asyncio.wait_for(ws.send_json(payload), 3)
            except Exception:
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
