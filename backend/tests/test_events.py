from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from starlette.websockets import WebSocketDisconnect


def test_restaurant_events(db_session, test_database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    from db_models import StaffAccountDB, StaffSessionDB
    from dependencies import get_db
    from main import app
    from routers import events

    factory = sessionmaker(bind=db_session.connection(), join_transaction_mode="create_savepoint")
    # Socket readers share the test transaction. Avoid overlapping nested savepoints.
    readers = sessionmaker(bind=db_session.connection(), join_transaction_mode="rollback_only")
    monkeypatch.setattr(events, "SessionLocal", readers)

    def test_db():
        with factory() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    owner = StaffAccountDB(
        restaurant_id=1, email="events@example.com", role="owner",
        password_hash="unused", password_change_required=False,
    )
    db_session.add(owner)
    db_session.flush()
    token = "test-events"
    session = StaffSessionDB(
        token_hash=events.token_digest(token), account_id=owner.id,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(session)
    db_session.commit()
    headers = {"origin": events.BROWSER_ORIGINS[0]}
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/events", headers=headers):
            pytest.fail("Missing cookie accepted")
        client.cookies.set(events.SESSION_COOKIE, token)
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/events"):
            pytest.fail("Missing origin accepted")
        with monkeypatch.context() as settings:
            settings.setattr(events, "HEARTBEAT_SECONDS", 0.1)
            with client.websocket_connect("/api/events", headers=headers) as idle:
                assert idle.receive_text() == "heartbeat"
        with client.websocket_connect("/api/events", headers=headers) as first, \
                client.websocket_connect("/api/events", headers=headers) as second:
            response = client.post("/api/tables", headers=headers, json={
                "number": 9723, "capacity": 4, "x": 0, "y": 0,
            })
            assert response.status_code == 201, response.text
            assert first.receive_text() == second.receive_text() == "changed"
            response = client.post("/api/reservations", headers=headers, json={
                "guest_name": "Test", "guest_count": 2, "table_ids": [response.json()["id"]],
                "starts_at": "2099-01-01T10:00:00Z", "ends_at": "2099-01-01T11:00:00Z",
            })
            assert response.status_code == 201, response.text
            assert first.receive_text() == second.receive_text() == "changed"
            db_session.delete(session)
            events.commit_and_notify(db_session, 1)
            assert first.receive()["code"] == second.receive()["code"] == 1008
    assert not events._listeners


@pytest.mark.anyio
async def test_only_notify_matching_restaurant_after_commit(monkeypatch, test_database_url):
    import asyncio
    from unittest.mock import Mock

    monkeypatch.setenv("DATABASE_URL", test_database_url)
    from routers import events

    loop = asyncio.get_running_loop()
    first, other = asyncio.Event(), asyncio.Event()
    monkeypatch.setattr(events, "_listeners", {1: {(loop, first)}, 2: {(loop, other)}})
    db = Mock()
    db.commit.side_effect = RuntimeError("Commit failed")
    with pytest.raises(RuntimeError, match="Commit failed"):
        events.commit_and_notify(db, 1)
    await asyncio.sleep(0)
    assert not first.is_set() and not other.is_set()

    db.commit.side_effect = None
    events.commit_and_notify(db, 1)
    await asyncio.sleep(0)
    assert first.is_set() and not other.is_set()
