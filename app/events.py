"""
app/events.py
=============
Kafka producer side of the event backbone.

Producers publish events to a durable TOPIC. Kafka persists them to disk, so
consumers can read them reliably — even if a consumer was down when the event
was produced, it catches up from its last committed offset.

Contrast with app/pubsub.py (Redis): that is ephemeral live fan-out for
connected WebSocket/SSE clients. Kafka is the durable pipeline that guarantees
every event gets processed. Two tools, two jobs.
"""

import json

from confluent_kafka import Producer

from app.config import settings

# The topic our notification events flow through.
TOPIC = "notification-events"

# One shared producer for the process. bootstrap.servers is the entry point to
# the Kafka cluster (it discovers the rest from there).
_producer = Producer({"bootstrap.servers": settings.kafka_bootstrap_servers})


def publish_event(event: dict) -> None:
    """
    Publish one event to the durable topic.

    produce() queues the message; flush() waits until it's actually written to
    the broker (so we know it's safely persisted before returning). At high
    volume you'd batch/flush less often, but flush-per-event is simplest and
    safest to start.
    """
    _producer.produce(TOPIC, json.dumps(event).encode("utf-8"))
    _producer.flush()
