# Real-Time Notification Platform

A production-grade, event-driven notification service. Other services publish a
notification for a user; the platform stores it durably, delivers it in real
time to online clients (WebSocket, with a Server-Sent Events fallback), and fans
it out to email, SMS and push through background workers with automatic retries.

The system is horizontally scalable and stateless: run as many API, consumer and
worker replicas as you need behind a load balancer, and real-time delivery still
works across all of them via Redis Pub/Sub.

## Features

- **JWT authentication** with bcrypt-hashed passwords.
- **Event-driven writes** — the API publishes to Kafka and returns `202` in
  milliseconds; slow work happens downstream.
- **Durable storage** in PostgreSQL, with schema migrations via Alembic.
- **Real-time delivery** over WebSocket, with SSE fallback for restricted
  networks, fanned out across instances with Redis Pub/Sub.
- **Reliable multi-channel fan-out** (email / SMS / push) via Celery workers
  with retries and backoff.
- **Observability** with Prometheus metrics and Grafana dashboards.
- **Nginx** at the edge for load balancing and WebSocket proxying.
- Fully containerized; the entire stack runs with a single command.

## Architecture

```
 client ─► Nginx ─► FastAPI (JWT, returns 202) ─► Kafka ─► Consumer ─┬─► PostgreSQL (durable row)
                        ▲                                             ├─► Redis Pub/Sub ─► WebSocket / SSE (live)
                        └──────── live push ──────────────────────────┘
                                                                      └─► Celery ─► email / SMS / push (retries)

 Prometheus scrapes /metrics from the app; Grafana graphs it.
```

A notification created on one instance is delivered to a WebSocket held by a
different instance: the consumer publishes to Redis, every instance subscribes,
and only the one holding the socket pushes to the client.

## Tech stack

| Layer            | Technology |
|------------------|------------|
| API              | FastAPI (ASGI, Uvicorn), Pydantic |
| Auth             | JWT (PyJWT), bcrypt |
| Database         | PostgreSQL, SQLAlchemy, Alembic |
| Real-time        | WebSockets, Server-Sent Events, Redis Pub/Sub |
| Event backbone   | Apache Kafka |
| Background jobs  | Celery (Redis broker) |
| Observability    | Prometheus, Grafana |
| Edge / packaging | Nginx, Docker, Docker Compose |

## Quick start (Docker Compose)

```bash
cp .env.example .env
# edit .env and set a strong SECRET_KEY:
#   python3 -c "import secrets; print(secrets.token_hex(32))"

docker compose up -d --build
```

Then:

- API (via Nginx): http://localhost:8080  — interactive docs at `/docs`
- Grafana: http://localhost:3000 (`admin` / `admin`)
- Prometheus: http://localhost:9090

Scale the API horizontally:

```bash
docker compose up -d --scale app=3
```

Stop everything (data persists in volumes):

```bash
docker compose down
```

## Local development

Requires a running PostgreSQL, Redis and Kafka (or just use the Compose stack
above and run the app against it).

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# apply migrations
alembic upgrade head

# run the API
uvicorn app.main:app --reload

# in separate terminals, run the workers
python -m app.consumer
celery -A app.celery_app worker --loglevel=info
```

## API

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/signup` | — | Create an account |
| POST | `/auth/login` | — | Obtain a JWT |
| GET | `/auth/me` | JWT | Current user |
| POST | `/notifications` | JWT | Publish a notification (async, `202`) |
| GET | `/notifications` | JWT | List your notifications (paginated) |
| PATCH | `/notifications/{id}/read` | JWT | Mark one read |
| WS | `/notifications/ws?token=<JWT>` | JWT | Real-time channel (WebSocket) |
| GET | `/notifications/stream?token=<JWT>` | JWT | Real-time channel (SSE) |
| GET | `/health` | — | Liveness/readiness probe |
| GET | `/metrics` | — | Prometheus metrics |

## Configuration

All configuration is read from environment variables (see `.env.example`):

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | JWT signing secret (keep private) |
| `DATABASE_URL` | PostgreSQL connection URL |
| `REDIS_URL` | Redis connection URL |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka bootstrap servers |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime |

## Project structure

```
app/
├── main.py          app assembly, lifespan, metrics middleware
├── config.py        settings from environment
├── database.py      engine, session, get_db dependency
├── models.py        SQLAlchemy models (User, Notification)
├── schemas.py       Pydantic request/response schemas
├── security.py      password hashing + JWT
├── dependencies.py  auth dependency (get_current_user)
├── ws_manager.py    per-instance WebSocket registry
├── pubsub.py        Redis publish/subscribe + SSE stream
├── events.py        Kafka producer
├── consumer.py      Kafka consumer (DB + Redis + Celery)
├── celery_app.py    Celery configuration
├── tasks.py         email / SMS / push tasks
├── metrics.py       Prometheus metrics
└── routers/         auth + notifications routes
alembic/             database migrations
monitoring/          Prometheus + Grafana config
nginx/               reverse proxy config
```
