"""
app/tasks.py
============
The background delivery tasks: email, SMS, push.

In a real system these call SendGrid / Twilio / APNs. We simulate those external
calls (we have no real accounts), including a FLAKY provider for `send_email` so
you can watch Celery's automatic RETRY behavior in action.

Each task is a normal Python function decorated with @celery_app.task. Calling
`send_email.delay(...)` does NOT run it here and now — it drops a message on the
Redis broker, and a Celery worker picks it up and runs it.
"""

import logging
import time

from app.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=5, default_retry_delay=1)
def send_email(self, to_email: str, subject: str) -> dict:
    """
    Simulate sending an email through a flaky provider.

    `bind=True` gives us `self`, so we can call self.retry(). We deliberately
    FAIL the first two attempts to demonstrate retries; the third succeeds.
    self.request.retries is how many times this task has already been retried.
    """
    attempt = self.request.retries + 1
    logger.info("[send_email] attempt %d -> %s | subject=%r", attempt, to_email, subject)

    if self.request.retries < 2:  # fail attempts 1 and 2
        logger.warning("[send_email] provider timeout on attempt %d; scheduling retry", attempt)
        # raise self.retry(...) re-queues the task after default_retry_delay seconds.
        raise self.retry(exc=RuntimeError("email provider timeout"))

    time.sleep(0.1)  # pretend the send takes a moment
    logger.info("[send_email] DELIVERED to %s on attempt %d", to_email, attempt)
    return {"channel": "email", "to": to_email, "status": "sent", "attempts": attempt}


@celery_app.task
def send_sms(to_number: str, text: str) -> dict:
    """Simulate sending an SMS (via e.g. Twilio)."""
    logger.info("[send_sms] SMS -> %s | %r", to_number, text)
    return {"channel": "sms", "to": to_number, "status": "sent"}


@celery_app.task
def send_push(device_token: str, title: str) -> dict:
    """Simulate sending a mobile push (via e.g. APNs/FCM)."""
    logger.info("[send_push] PUSH -> %s | %r", device_token, title)
    return {"channel": "push", "to": device_token, "status": "sent"}
