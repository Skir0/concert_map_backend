from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from datetime import datetime, timezone
from collections import deque
from uuid import uuid4

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.dependencies import get_user_from_token
from app.db.database import async_session
from app.schemas.support import WSEvent, WSInboundEvent, WSMessageData
from app.services.support import get_chat_for_access, is_admin, mark_chat_read, send_message
from app.api.support import message_response


class SupportConnectionManager:
    """Хранит подписки WebSocket в памяти процесса для MVP с одним инстансом.

    PostgreSQL остается постоянным источником сообщений. Этот реестр отвечает
    только за доставку: какие подключенные сокеты подписаны на конкретный чат.
    При запуске нескольких инстансов рассылку нужно заменить общим realtime-
    адаптером, например Redis Pub/Sub.
    """

    def __init__(self):
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._subscriptions: dict[int, set[WebSocket]] = defaultdict(set)
        self._admin_connections: set[WebSocket] = set()
        self._message_attempts: dict[int, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket, is_admin: bool = False):
        await websocket.accept()
        async with self._lock:
            self._connections[user_id].add(websocket)
            if is_admin:
                self._admin_connections.add(websocket)

    async def disconnect(self, user_id: int, websocket: WebSocket):
        async with self._lock:
            self._connections[user_id].discard(websocket)
            # Удаляем также устаревшие подписки: иначе отключившийся сокет
            # останется во всех чатах, к которым он подключался.
            for subscribers in self._subscriptions.values():
                subscribers.discard(websocket)
            self._admin_connections.discard(websocket)

    async def join(self, chat_id: int, websocket: WebSocket):
        async with self._lock:
            self._subscriptions[chat_id].add(websocket)

    async def leave(self, chat_id: int, websocket: WebSocket):
        async with self._lock:
            self._subscriptions[chat_id].discard(websocket)

    async def send(self, websocket: WebSocket, payload: dict):
        try:
            await websocket.send_json(payload)
        except Exception:
            pass

    async def broadcast_chat(self, chat_id: int, payload: dict, exclude: WebSocket | None = None):
        async with self._lock:
            recipients = list(self._subscriptions.get(chat_id, set()))
        await asyncio.gather(*(self.send(ws, payload) for ws in recipients if ws is not exclude))

    async def broadcast_admin(self, payload: dict, exclude: WebSocket | None = None):
        async with self._lock:
            recipients = list(self._admin_connections)
        await asyncio.gather(*(self.send(ws, payload) for ws in recipients if ws is not exclude))

    async def allow_message(self, user_id: int) -> bool:
        """Применяет лимит сообщений на пользователя без новой инфраструктуры.

        Очередь намеренно хранится в памяти процесса. Она защищает один инстанс;
        при горизонтальном масштабировании потребуется общий rate limiter.
        """
        now = time.monotonic()
        async with self._lock:
            attempts = self._message_attempts[user_id]
            while attempts and now - attempts[0] >= 10:
                attempts.popleft()
            if len(attempts) >= 10:
                return False
            attempts.append(now)
            return True


manager = SupportConnectionManager()


async def support_websocket(websocket: WebSocket):
    # Браузер уже получил HttpOnly JWT-cookie через /api/auth/login.
    # Чтение cookie во время handshake не раскрывает токен в query string.
    token = websocket.cookies.get("users_access_token")
    async with async_session() as db:
        try:
            user = await get_user_from_token(token, db)
        except Exception:
            await websocket.close(code=1008, reason="Authentication required")
            return

    async with async_session() as db:
        try:
            user_is_admin = await is_admin(db, user.id)
        except Exception:
            user_is_admin = False
    await manager.connect(user.id, websocket, is_admin=user_is_admin)
    connection_id = str(uuid4())
    await manager.send(websocket, {
        "event": "connection_ready",
        "data": {"connection_id": connection_id, "user_id": user.id, "server_time": datetime.now(timezone.utc).isoformat()},
    })
    try:
        while True:
            try:
                inbound = WSInboundEvent.model_validate(await websocket.receive_json())
            except ValidationError as exc:
                await manager.send(websocket, {"event": "message_error", "data": {"code": "INVALID_EVENT", "message": str(exc)}})
                continue
            except WebSocketDisconnect:
                break

            data = inbound.data
            chat_id = data.get("chat_id")
            if not isinstance(chat_id, int) or chat_id <= 0:
                await manager.send(websocket, {"event": "message_error", "request_id": inbound.request_id, "data": {"code": "INVALID_CHAT_ID", "message": "chat_id is required"}})
                continue

            async with async_session() as db:
                try:
                    chat = await get_chat_for_access(db, chat_id, user)
                    if inbound.event == WSEvent.JOIN_CHAT:
                        await manager.join(chat_id, websocket)
                        await manager.send(websocket, {"event": "chat_joined", "request_id": inbound.request_id, "data": {"chat_id": chat_id}})
                    elif inbound.event == WSEvent.LEAVE_CHAT:
                        await manager.leave(chat_id, websocket)
                        await manager.send(websocket, {"event": "chat_left", "request_id": inbound.request_id, "data": {"chat_id": chat_id}})
                    elif inbound.event == WSEvent.SEND_MESSAGE:
                        if not await manager.allow_message(user.id):
                            await manager.send(websocket, {"event": "message_error", "request_id": inbound.request_id, "data": {"code": "RATE_LIMITED", "message": "Too many messages"}})
                            continue
                        message_data = WSMessageData.model_validate(data)
                        message, changed_chat, created = await send_message(
                            db, user, message_data.chat_id, message_data.client_message_id, message_data.body
                        )
                        # send_message уже выполнил commit. Доставка — это realtime-
                        # уведомление без гарантии сохранности; после reconnect
                        # клиент восстановит ту же запись через sync.
                        response = message_response(message, changed_chat.user_id).model_dump(mode="json")
                        await manager.send(websocket, {"event": "message_sent", "request_id": inbound.request_id, "data": {"message": response}})
                        if created:
                            await manager.broadcast_chat(chat_id, {"event": "new_message", "data": {"message": response}}, exclude=websocket)
                            chat_payload = {
                                "id": changed_chat.id,
                                "user_id": changed_chat.user_id,
                                "assigned_admin_id": changed_chat.assigned_admin_id,
                                "status": changed_chat.status.value,
                                "subject": changed_chat.subject,
                                "last_message_at": changed_chat.last_message_at.isoformat() if changed_chat.last_message_at else None,
                                "closed_at": changed_chat.closed_at.isoformat() if changed_chat.closed_at else None,
                                "created_at": changed_chat.created_at.isoformat(),
                                "updated_at": changed_chat.updated_at.isoformat(),
                            }
                            await manager.broadcast_chat(chat_id, {"event": "chat_updated", "data": {"chat": chat_payload}})
                            await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat": chat_payload}})
                    elif inbound.event == WSEvent.MARK_READ:
                        read_cursor = data.get("last_read_message_id")
                        if read_cursor is not None and (not isinstance(read_cursor, int) or isinstance(read_cursor, bool) or read_cursor < 0):
                            raise HTTPException(status_code=422, detail="Invalid read cursor")
                        read = await mark_chat_read(db, user, chat_id, read_cursor)
                        payload = {
                            "chat_id": read.chat_id,
                            "user_id": read.user_id,
                            "last_read_message_id": read.last_read_message_id,
                            "updated_at": read.updated_at.isoformat(),
                        }
                        await manager.send(websocket, {"event": "read_updated", "request_id": inbound.request_id, "data": payload})
                        await manager.broadcast_chat(chat_id, {"event": "read_updated", "data": payload}, exclude=websocket)
                        await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat_id": chat_id, "read": payload}})
                    elif inbound.event == WSEvent.SYNC:
                        # После reconnect клиент передает последний сохраненный id.
                        # Это закрывает разрыв между commit в БД и потерянным
                        # WebSocket-фреймом.
                        after_id = data.get("after_message_id", 0)
                        if not isinstance(after_id, int) or after_id < 0:
                            raise ValueError("after_message_id must be a non-negative integer")
                        from sqlalchemy import select
                        from app.models.support import SupportMessage
                        messages = list((await db.scalars(select(SupportMessage).where(SupportMessage.chat_id == chat_id, SupportMessage.id > after_id).order_by(SupportMessage.id).limit(100))).all())
                        await manager.send(websocket, {"event": "sync_result", "request_id": inbound.request_id, "data": {"chat_id": chat_id, "messages": [message_response(item, chat.user_id).model_dump(mode="json") for item in messages]}})
                except ValidationError as exc:
                    await manager.send(websocket, {"event": "message_error", "request_id": inbound.request_id, "data": {"code": "INVALID_PAYLOAD", "message": str(exc)}})
                except ValueError as exc:
                    await manager.send(websocket, {"event": "message_error", "request_id": inbound.request_id, "data": {"code": "INVALID_SYNC", "message": str(exc)}})
                except HTTPException as exc:
                    codes = {
                        401: "UNAUTHENTICATED",
                        403: "FORBIDDEN",
                        404: "CHAT_NOT_FOUND",
                        409: "CHAT_STATE_CONFLICT",
                        422: "INVALID_PAYLOAD",
                        429: "RATE_LIMITED",
                    }
                    code = codes.get(exc.status_code, "SUPPORT_ERROR")
                    await manager.send(websocket, {"event": "message_error", "request_id": inbound.request_id, "data": {"code": code, "message": str(exc.detail)}})
    finally:
        await manager.disconnect(user.id, websocket)
