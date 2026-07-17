"""
app/main.py
===========
The ENTRY POINT of our Notification Service.

This module's only job (for now) is to:
  1. Create the FastAPI application object.
  2. Define our very first HTTP route so we can prove the server works.

It is imported and run by the ASGI server (Uvicorn), NOT executed directly
by us with `python main.py`. See the README for how to start it.
"""

import asyncio
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.metrics import http_request_duration_seconds, http_requests_total
from app.pubsub import redis_subscriber
from app.routers import auth, notifications  # route modules


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs startup logic before the app serves requests, and shutdown logic after.

    On startup we launch the Redis subscriber as a background task, so THIS
    instance listens for notification events and delivers them to its local
    WebSocket connections. On shutdown we cancel it cleanly.
    """
    task = asyncio.create_task(redis_subscriber())  # startup: begin listening
    yield                                           # app serves requests here
    task.cancel()                                   # shutdown: stop listening


# Create THE application object. This single object is the heart of the whole
# service: every route, every websocket, every piece of middleware will be
# attached to it. Uvicorn imports this object and asks it to handle each
# incoming request. We name it `app` by convention (Uvicorn looks for it).
app = FastAPI(
    title="Notification Service",
    version="0.1.0",
    description="A production-grade real-time notification platform (in progress).",
    lifespan=lifespan,
)

# Attach the routers. Their routes are now part of the app.
app.include_router(auth.router)
app.include_router(notifications.router)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """
    Wraps EVERY HTTP request: times it and records the count + latency metrics.
    Runs before the route (start timer) and after (record), so it observes the
    full request lifecycle.

    We label by request.url.path here for simplicity. NOTE (real-world caveat):
    using the raw path as a label can explode cardinality (/notifications/1/read,
    /2/read, ...). In production you'd use the ROUTE TEMPLATE
    (/notifications/{id}/read) instead, to keep the label set bounded.
    """
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    path = request.url.path
    http_requests_total.labels(request.method, path, response.status_code).inc()
    http_request_duration_seconds.labels(request.method, path).observe(elapsed)
    return response


@app.get("/metrics")
def metrics() -> Response:
    """
    The endpoint Prometheus scrapes. generate_latest() renders all registered
    metrics in Prometheus's text exposition format.
    """
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
def health_check():
    """
    A 'health check' endpoint.

    Why it exists: load balancers (Nginx) and orchestrators (Kubernetes) need a
    cheap URL they can poll to ask 'is this server alive and ready?'. By
    convention that URL is /health. If it returns 200 OK, traffic is sent here;
    if it stops responding, the server is pulled out of rotation automatically.

    This is the FIRST endpoint professionals add to any new service — before
    any business logic — because you cannot operate what you cannot observe.

    We include INSTANCE_ID (set per replica) so we can SEE which backend the
    load balancer routed us to.
    """
    return {"status": "ok", "instance": os.environ.get("INSTANCE_ID", "?")}


@app.get("/")
def root():
    """The home route — a friendly hello so a human hitting the base URL sees life."""
    return {"service": "Notification Service", "message": "Hello. The server is alive."}
