"""
app/celery_app.py
=================
The Celery application object — the background task system.

- broker:  where tasks WAIT to be run. We use Redis (already in our stack).
- backend: where task RESULTS are stored (also Redis), so callers can fetch them.

A separate `celery worker` process imports this, connects to the broker, and
runs whatever tasks land on the queue. Start a worker with:

    celery -A app.celery_app worker --loglevel=info
"""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "notifications",
    broker=settings.redis_url,   # the task queue lives in Redis
    backend=settings.redis_url,  # task results stored in Redis too
    include=["app.tasks"],       # modules to import so tasks get registered
)

# Sensible defaults.
celery_app.conf.update(
    task_track_started=True,          # record when a task starts (not just queued/done)
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)
