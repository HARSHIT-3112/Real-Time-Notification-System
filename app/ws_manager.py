"""
app/ws_manager.py
=================
An in-memory registry of the WebSocket connections held by THIS process.

Each app instance has its own manager and only knows about its own sockets. To
deliver a notification to a user whose socket might live on a DIFFERENT instance,
we broadcast the event over Redis Pub/Sub (see app/pubsub.py); every instance's
subscriber then calls deliver_local(), and only the instance that actually holds
the socket sends anything.
"""

from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        # user_id -> set of that user's live sockets ON THIS INSTANCE.
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[user_id].add(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if conns:
            conns.discard(websocket)
            if not conns:
                del self._connections[user_id]

    async def deliver_local(self, user_id: int, message: dict) -> None:
        """
        Send a message to this user's sockets ON THIS INSTANCE (if any).

        Called by the Redis subscriber (which runs in the event loop), so it can
        simply `await` the sends — no threadsafe bridge needed anymore. If this
        instance holds none of the user's sockets, this is a no-op.
        """
        for ws in list(self._connections.get(user_id, ())):
            try:
                await ws.send_json(message)
            except Exception:
                self.disconnect(user_id, ws)


# One manager per process (singleton).
manager = ConnectionManager()
