"""
app/consumer.py
===============
The Kafka consumer worker — the heart of the pipeline.

It reads events from the "notification-events" topic and, for each one:
  1. creates the Notification row in Postgres          (durable record)
  2. publishes it to Redis  -> live WebSocket/SSE       (instant, if online)
  3. enqueues Celery tasks  -> email / SMS / push       (reliable, retried)

It does the FAST work inline (steps 1-2) and HANDS OFF the slow work (step 3) to
Celery, so the consume loop never blocks on email/SMS providers.

Run it as its own process:
    python -m app.consumer
"""

import json
import logging

from confluent_kafka import Consumer

from app.config import settings
from app.database import SessionLocal
from app.events import TOPIC
from app.models import Notification, User
from app.pubsub import publish_notification
from app.schemas import NotificationRead
from app.tasks import send_email, send_push, send_sms

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("consumer")


def process_event(event: dict) -> None:
    """Turn one event into a stored + delivered notification."""
    db = SessionLocal()
    try:
        user = db.get(User, event["user_id"])
        if user is None:
            logger.warning("event for unknown user %s — skipping", event["user_id"])
            return

        # (1) durable record
        notification = Notification(
            user_id=user.id,
            message=event["message"],
            title=event.get("title"),
            priority=event.get("priority", 0),
        )
        db.add(notification)
        db.commit()
        db.refresh(notification)

        data = NotificationRead.model_validate(notification).model_dump(mode="json")
        user_email, user_id = user.email, user.id
    finally:
        db.close()

    # (2) live delivery via Redis -> whichever app instance holds the socket
    publish_notification(user_id, data)

    # (3) hand off slow channels to Celery (returns immediately; workers do the work)
    send_email.delay(user_email, data["title"] or "New notification")
    send_sms.delay(f"+1555000{user_id:04d}", data["message"])
    send_push.delay(f"device-{user_id}", data["title"] or data["message"][:24])

    logger.info(
        "processed event -> notification id=%s user=%s (db + live + email/sms/push queued)",
        data["id"], user_id,
    )


def main() -> None:
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap_servers,
        "group.id": "notification-workers",   # the consumer group (scale by adding more)
        "auto.offset.reset": "earliest",
        "enable.auto.commit": True,
    })
    consumer.subscribe([TOPIC])
    logger.info("consumer started; waiting for events on %r ...", TOPIC)
    try:
        while True:
            msg = consumer.poll(1.0)          # wait up to 1s for a message
            if msg is None:
                continue
            if msg.error():
                logger.error("kafka error: %s", msg.error())
                continue
            try:
                process_event(json.loads(msg.value()))
            except Exception:
                logger.exception("failed to process event")  # don't kill the loop
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
