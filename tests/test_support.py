from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

import app.api.support_ws as support_ws_module
from app.api.support_ws import manager
from app.main import app
from app.models.rbac import Role, user_roles
from app.models.support import SupportChat, SupportMessage, SupportChatStatus
from app.models.user import User
from app.services.auth import COOKIE_NAME, create_access_token


class FakeWebSocket:
    def __init__(self, token: str):
        self.cookies = {COOKIE_NAME: token}
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
        self.accepted = False

    async def accept(self):
        self.accepted = True

    async def receive_json(self):
        value = await self.incoming.get()
        if value is None:
            from starlette.websockets import WebSocketDisconnect
            raise WebSocketDisconnect(code=1000)
        return value

    async def send_json(self, value):
        await self.outgoing.put(value)

    async def close(self, code=1000, reason=None):
        await self.outgoing.put({"event": "closed", "code": code, "reason": reason})

    async def next_event(self):
        return await asyncio.wait_for(self.outgoing.get(), timeout=1)


class FakeSessionContext:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *_):
        return False


def fake_async_session():
    return FakeSessionContext()


async def make_admin(sessions, user_id: int = 2) -> None:
    async with sessions.begin() as session:
        role = await session.scalar(select(Role).where(Role.name == "admin"))
        if role is None:
            role = Role(name="admin")
            session.add(role)
            await session.flush()
        await session.execute(
            insert(user_roles).values(user_id=user_id, role_id=role.id).on_conflict_do_nothing()
        )


def clear_manager() -> None:
    manager._connections.clear()
    manager._subscriptions.clear()
    manager._admin_connections.clear()
    manager._message_attempts.clear()


@pytest.mark.asyncio
async def test_support_chat_is_reused_and_recreated_after_close(registered_database_client):
    client, sessions = registered_database_client
    await client.post("/api/auth/login", json={"email": "user1@example.com", "password": "test-password"})
    response = await client.post("/api/support/chats", json={"subject": "First"})
    assert response.status_code == 201
    first = response.json()
    assert first["status"] == "open"

    reused = await client.post("/api/support/chats", json={"subject": "Ignored"})
    assert reused.status_code == 200
    assert reused.json()["id"] == first["id"]

    closed = await client.post(f"/api/support/chats/{first['id']}/close", json={})
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    second = await client.post("/api/support/chats", json={"subject": "Second"})
    assert second.status_code == 200
    assert second.json()["id"] == first["id"]
    assert second.json()["status"] == "closed"


@pytest.mark.asyncio
async def test_support_chat_access_and_admin_status(registered_database_client):
    client, sessions = registered_database_client
    await make_admin(sessions)
    await client.post("/api/auth/login", json={"email": "user1@example.com", "password": "test-password"})
    owner = client.cookies.get(COOKIE_NAME)
    created = await client.post("/api/support/chats", json={"subject": "Private"})
    chat_id = created.json()["id"]

    client.cookies.set(COOKIE_NAME, create_access_token(3))
    forbidden = await client.get(f"/api/support/chats/{chat_id}")
    assert forbidden.status_code == 403

    client.cookies.set(COOKIE_NAME, create_access_token(2))
    updated = await client.patch(
        f"/api/support/admin/chats/{chat_id}/status",
        json={"status": "in_progress"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"

    client.cookies.set(COOKIE_NAME, owner)


def test_support_websocket_authentication(registered_database_client, monkeypatch):
    client, sessions = registered_database_client
    monkeypatch.setattr("app.api.support_ws.async_session", sessions)
    clear_manager()
    with TestClient(app) as ws_client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with ws_client.websocket_connect("/ws/support"):
                pass
        assert exc_info.value.code == 1008
    clear_manager()


@pytest.mark.asyncio
async def test_support_websocket_delivers_and_persists_message(registered_database_client, monkeypatch):
    client, sessions = registered_database_client
    await make_admin(sessions)
    await client.post("/api/auth/login", json={"email": "user1@example.com", "password": "test-password"})
    created = await client.post("/api/support/chats", json={"subject": "Realtime"})
    chat_id = created.json()["id"]
    chat = SupportChat(
        id=chat_id, user_id=1, status=SupportChatStatus.OPEN,
        created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    message = SupportMessage(
        id=1, chat_id=chat_id, sender_id=1, client_message_id=uuid4(), body="Hello",
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(support_ws_module, "async_session", fake_async_session)
    monkeypatch.setattr(support_ws_module, "get_user_from_token", _fake_auth)
    monkeypatch.setattr(support_ws_module, "get_chat_for_access", lambda db, chat_id, user: _chat(chat))
    monkeypatch.setattr(
        support_ws_module,
        "send_message",
        lambda db, user, chat_id, client_message_id, body: _sent(message, chat),
    )
    clear_manager()

    user_token = create_access_token(1)
    admin_token = create_access_token(2)
    client_message_id = str(uuid4())
    user_ws = FakeWebSocket(user_token)
    admin_ws = FakeWebSocket(admin_token)
    user_task = asyncio.create_task(support_ws_module.support_websocket(user_ws))
    admin_task = asyncio.create_task(support_ws_module.support_websocket(admin_ws))
    assert (await user_ws.next_event())["event"] == "connection_ready"
    assert (await admin_ws.next_event())["event"] == "connection_ready"
    await user_ws.incoming.put({"event": "join_chat", "data": {"chat_id": chat_id}})
    await admin_ws.incoming.put({"event": "join_chat", "data": {"chat_id": chat_id}})
    assert (await user_ws.next_event())["event"] == "chat_joined"
    assert (await admin_ws.next_event())["event"] == "chat_joined"
    await user_ws.incoming.put({
        "event": "send_message", "request_id": "send-1",
        "data": {"chat_id": chat_id, "client_message_id": client_message_id, "body": "Hello"},
    })
    assert (await user_ws.next_event())["event"] == "message_sent"
    assert (await admin_ws.next_event())["event"] == "new_message"
    await user_ws.incoming.put(None)
    await admin_ws.incoming.put(None)
    await asyncio.gather(user_task, admin_task)
    clear_manager()


@pytest.mark.asyncio
async def test_support_websocket_duplicate_client_message_is_idempotent(registered_database_client, monkeypatch):
    client, sessions = registered_database_client
    await client.post("/api/auth/login", json={"email": "user1@example.com", "password": "test-password"})
    created = await client.post("/api/support/chats", json={"subject": "Retry"})
    chat_id = created.json()["id"]
    chat = SupportChat(
        id=chat_id, user_id=1, status=SupportChatStatus.OPEN,
        created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    message = SupportMessage(
        id=10, chat_id=chat_id, sender_id=1, client_message_id=uuid4(), body="Retry me",
        created_at=datetime.now(timezone.utc),
    )
    attempts = 0

    async def fake_send(*_args):
        nonlocal attempts
        attempts += 1
        return message, chat, attempts == 1

    monkeypatch.setattr(support_ws_module, "async_session", fake_async_session)
    monkeypatch.setattr(support_ws_module, "get_user_from_token", _fake_auth)
    monkeypatch.setattr(support_ws_module, "get_chat_for_access", lambda db, chat_id, user: _chat(chat))
    monkeypatch.setattr(support_ws_module, "send_message", fake_send)
    clear_manager()
    payload = {
        "event": "send_message",
        "data": {"chat_id": chat_id, "client_message_id": str(uuid4()), "body": "Retry me"},
    }

    websocket = FakeWebSocket(create_access_token(1))
    task = asyncio.create_task(support_ws_module.support_websocket(websocket))
    assert (await websocket.next_event())["event"] == "connection_ready"
    await websocket.incoming.put(payload)
    first = await websocket.next_event()
    assert first["event"] == "message_sent"
    await websocket.incoming.put(payload)
    second = await websocket.next_event()
    assert second["event"] == "message_sent"
    assert second["data"]["message"]["id"] == first["data"]["message"]["id"]
    await websocket.incoming.put(None)
    await task
    assert attempts == 2
    clear_manager()


def _fake_user(user_id: int) -> User:
    return User(id=user_id, name=f"user{user_id}", email=f"user{user_id}@example.com", password_hash="hash", virify=True)


async def _fake_auth(token, db) -> User:
    return _fake_user(2 if token and token.endswith("admin") else 1)


async def _chat(chat: SupportChat) -> SupportChat:
    return chat


async def _sent(message: SupportMessage, chat: SupportChat):
    return message, chat, True


class _SendSession:
    def __init__(self):
        self.committed = False

    async def commit(self):
        self.committed = True

    async def refresh(self, *_):
        return None

    def add(self, *_):
        return None


@pytest.mark.asyncio
async def test_closed_chat_reopens_for_user_and_admin(monkeypatch):
    from app.services import support as support_service

    user_chat = SupportChat(
        id=101,
        user_id=1,
        status=SupportChatStatus.CLOSED,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    admin_chat = SupportChat(
        id=102,
        user_id=1,
        status=SupportChatStatus.CLOSED,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    async def fake_access(db, chat_id, user, lock=False):
        return user_chat if chat_id == 101 else admin_chat

    async def fake_existing(db, chat_id, sender_id, client_message_id):
        return None

    monkeypatch.setattr(support_service, "get_chat_for_access", fake_access)
    monkeypatch.setattr(support_service, "get_message_by_client_id", fake_existing)
    monkeypatch.setattr(support_service, "encrypt_message", lambda *_: (b"ciphertext", 1))

    db = _SendSession()
    await support_service.send_message(db, _fake_user(1), 101, uuid4(), "hello")
    assert db.committed
    assert user_chat.status == SupportChatStatus.WAITING_ADMIN
    assert user_chat.closed_at is None

    db = _SendSession()
    await support_service.send_message(db, _fake_user(2), 102, uuid4(), "hello")
    assert db.committed
    assert admin_chat.status == SupportChatStatus.WAITING_USER
    assert admin_chat.closed_at is None
