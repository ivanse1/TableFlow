"""Restaurant-scoped notifications for a single application process."""

import asyncio
from datetime import UTC, datetime
from threading import Lock

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from database import SessionLocal
from db_models import StaffAccountDB, StaffSessionDB
from routers.auth import BROWSER_ORIGINS, SESSION_COOKIE, token_digest

router = APIRouter()
HEARTBEAT_SECONDS = 30
_lock = Lock()
_listeners: dict[int, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}


def commit_and_notify(session: Session, restaurant_id: int) -> None:
    session.commit()
    with _lock:
        for loop, changed in _listeners.get(restaurant_id, ()):
            if not loop.is_closed():
                loop.call_soon_threadsafe(changed.set)


def session_restaurant(digest: str) -> int | None:
    with SessionLocal() as db:
        return db.scalar(
            select(StaffAccountDB.restaurant_id)
            .join(StaffSessionDB, StaffSessionDB.account_id == StaffAccountDB.id)
            .where(
                StaffSessionDB.token_hash == digest,
                StaffSessionDB.expires_at > datetime.now(UTC),
                StaffAccountDB.password_change_required.is_(False),
            )
        )


@router.websocket("/api/events")
async def events(socket: WebSocket):
    token = socket.cookies.get(SESSION_COOKIE)
    if not token or socket.headers.get("origin") not in BROWSER_ORIGINS:
        await socket.close(code=1008)
        return
    digest = token_digest(token)
    restaurant_id = await run_in_threadpool(session_restaurant, digest)
    if restaurant_id is None:
        await socket.close(code=1008)
        return

    changed = asyncio.Event()
    listener = (asyncio.get_running_loop(), changed)
    with _lock:
        _listeners.setdefault(restaurant_id, set()).add(listener)
    incoming = None
    try:
        await socket.accept()
        incoming = asyncio.create_task(socket.receive())
        while True:
            pending = asyncio.create_task(changed.wait())
            try:
                await asyncio.wait(
                    {incoming, pending}, timeout=HEARTBEAT_SECONDS, return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                pending.cancel()
            if incoming.done():
                if incoming.result()["type"] == "websocket.receive":
                    await socket.close(code=1008)
                return
            if await run_in_threadpool(session_restaurant, digest) != restaurant_id:
                await socket.close(code=1008)
                return
            if changed.is_set():
                changed.clear()
                await socket.send_text("changed")
            else:
                await socket.send_text("heartbeat")
    except WebSocketDisconnect:
        pass
    finally:
        if incoming is not None:
            incoming.cancel()
        with _lock:
            _listeners[restaurant_id].discard(listener)
            if not _listeners[restaurant_id]:
                del _listeners[restaurant_id]
