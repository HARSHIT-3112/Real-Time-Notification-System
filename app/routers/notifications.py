"""
app/routers/notifications.py
============================
Routes for managing notifications. All protected: you must be logged in, and you
only ever act on YOUR OWN notifications.
"""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.dependencies import get_current_user
from app.models import Notification, User
from app.schemas import NotificationCreate, NotificationRead
from fastapi.responses import StreamingResponse

from app.events import publish_event
from app.metrics import notifications_published_total
from app.pubsub import user_event_stream
from app.security import decode_access_token
from app.ws_manager import manager

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_notification(
    payload: NotificationCreate,
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    Accept a notification for asynchronous processing (event-driven).

    Instead of writing to the DB inline, we PUBLISH an event to Kafka and return
    202 Accepted immediately. The Kafka consumer then creates the notification,
    pushes it live, and fans out email/SMS/push. The request is fast and never
    blocks on any of that slow work.

    THE SECURITY POINT still holds: user_id comes from current_user.id (the
    verified token), never from the client body — even in the event payload.
    """
    publish_event({
        "user_id": current_user.id,     # owner from the TOKEN — unforgeable
        "message": payload.message,
        "title": payload.title,
        "priority": payload.priority,
    })
    notifications_published_total.inc()  # domain metric: one more event accepted
    return {"status": "accepted", "detail": "Notification queued for processing"}


@router.get("", response_model=list[NotificationRead])
def list_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100, description="max rows to return (page size)"),
    offset: int = Query(0, ge=0, description="rows to skip (for paging)"),
) -> list[Notification]:
    """
    List the current user's notifications, newest first, one page at a time.

    - WHERE user_id == current_user.id  -> only MY notifications (the access boundary)
    - ORDER BY created_at DESC           -> newest first
    - LIMIT/OFFSET                       -> pagination; never dump the whole table

    `limit` and `offset` are query-string params (e.g. /notifications?limit=20&offset=40).
    Query(..., ge=..., le=...) makes FastAPI VALIDATE them (limit must be 1..100),
    rejecting bad values with a 422 before our code runs.
    """
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)  # bound to the TOKEN's user
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return db.execute(stmt).scalars().all()


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Notification:
    """
    Mark ONE of the current user's notifications as read.

    notification_id comes from the URL path (e.g. PATCH /notifications/42/read).

    The lookup folds the ownership check INTO the query: we ask for the row that
    is BOTH this id AND owned by current_user. If it returns nothing, the
    notification either doesn't exist OR belongs to someone else — we treat both
    the same and return 404, so we never reveal the existence of others' data.
    """
    notification = db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,  # ownership baked into the lookup
        )
    ).scalar_one_or_none()

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )

    notification.is_read = True  # mutate the loaded object...
    db.commit()                  # ...and persist. (Idempotent: re-marking is fine.)
    db.refresh(notification)
    return notification


@router.websocket("/ws")
async def notifications_ws(websocket: WebSocket, token: str = Query(...)) -> None:
    """
    The real-time channel. A client connects to:
        ws://<host>/notifications/ws?token=<JWT>

    Why the token is in the QUERY STRING, not an Authorization header: browsers'
    WebSocket API can't set custom headers on the handshake, so passing the JWT
    as a query param is the common pattern. We authenticate BEFORE accepting.

    After authenticating we register the socket and then loop forever, waiting.
    We don't expect messages from the client here — the await both keeps the
    connection alive and lets us detect when the client disconnects.
    """
    # 1. Authenticate the token (reject with a policy-violation close if bad).
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 2. Confirm the user still exists (brief DB session, then release it).
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
    finally:
        db.close()
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 3. Register and hold the connection open.
    await manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()  # blocks until a message or disconnect
    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)


@router.get("/stream")
async def stream_notifications(token: str = Query(...)) -> StreamingResponse:
    """
    SSE fallback: a plain-HTTP real-time stream for clients that can't use
    WebSockets. Connect with:  GET /notifications/stream?token=<JWT>

    The token is a query param because the browser's EventSource API (like the
    WebSocket API) can't set custom headers. We authenticate, then return a
    StreamingResponse whose body is our SSE generator. media_type
    "text/event-stream" is what tells the browser "this is an SSE stream".
    """
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    db = SessionLocal()
    try:
        user = db.get(User, user_id)
    finally:
        db.close()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    return StreamingResponse(
        user_event_stream(user_id),
        media_type="text/event-stream",
    )
