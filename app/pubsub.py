"""
app/pubsub.py
=============
Redis Pub/Sub glue for cross-instance real-time delivery.

Flow:
  create_notification (any instance) --publish--> Redis channel "notifications"
  every instance's subscriber        --receive--> deliver_local() to its own sockets

Two Redis clients on purpose:
  - a SYNC client for publishing (called from our sync route handler; publish is
    a quick fire-and-forget, so a plain sync call is simplest and safe).
  - an ASYNC client for the long-running subscriber loop (lives in the event loop
    alongside the WebSocket connections).
"""

import json

import redis                # sync client (for publishing)
import redis.asyncio as aioredis  # async client (for subscribing)

from app.config import settings
from app.ws_manager import manager

CHANNEL = "notifications"

# One shared sync client for publishing.
_publisher = redis.Redis.from_url(settings.redis_url, decode_responses=True)


def publish_notification(user_id: int, notification: dict) -> None:
    """
    Broadcast a notification event to ALL app instances via Redis.

    We don't send to any socket here — we just publish the event. Whichever
    instance holds the user's socket will deliver it from its subscriber.
    """
    _publisher.publish(
        CHANNEL,
        json.dumps({"user_id": user_id, "notification": notification}),
    )


async def redis_subscriber() -> None:
    """
    Long-running background task (one per app instance). Subscribes to the
    channel and, for every published event, delivers to THIS instance's local
    sockets. Started/stopped by the app lifespan (see app/main.py).
    """
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(CHANNEL)
    try:
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue  # skip subscribe-confirmation messages
            data = json.loads(message["data"])
            await manager.deliver_local(data["user_id"], data["notification"])
    finally:
        await pubsub.aclose()
        await client.aclose()


async def user_event_stream(user_id: int):
    """
    An async generator yielding SSE-formatted text for ONE user's notifications.
    Used by the SSE endpoint (GET /notifications/stream).

    SSE wire format: each event is `data: <payload>\\n\\n`. A line starting with
    `:` is a comment we send periodically as a keep-alive so idle proxies don't
    drop the connection.

    Each SSE connection gets its own Redis subscription. It receives every event
    on the channel and yields only the ones for THIS user. (A per-user channel
    would avoid receiving others' events — an optimization for later.)
    """
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(CHANNEL)
    try:
        while True:
            # Wait up to 15s for an event; None means "timed out" -> send keep-alive.
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=15
            )
            if message is None:
                yield ": keep-alive\n\n"
                continue
            data = json.loads(message["data"])
            if data["user_id"] == user_id:
                yield f"data: {json.dumps(data['notification'])}\n\n"
    finally:
        await pubsub.aclose()
        await client.aclose()
