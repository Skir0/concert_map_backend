from __future__ import annotations

import asyncio
from collections import defaultdict

from fastapi import WebSocket, WebSocketDisconnect

from app.core.dependencies import get_user_from_token
from app.db.database import async_session
from app.schemas.news import NewsResponse


class NotificationConnectionManager:
    def __init__(self):
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            connections = self._connections.get(user_id)
            if connections is not None:
                connections.discard(websocket)
                if not connections:
                    self._connections.pop(user_id, None)

    async def send(self, websocket: WebSocket, payload: dict) -> None:
        try:
            await websocket.send_json(payload)
        except Exception:
            pass

    async def broadcast(self, payload: dict) -> int:
        async with self._lock:
            recipients = [websocket for sockets in self._connections.values() for websocket in sockets]
        await asyncio.gather(*(self.send(websocket, payload) for websocket in recipients))
        return len(recipients)


manager = NotificationConnectionManager()


def news_payload(news) -> dict:
    return NewsResponse.model_validate(news).model_dump(mode="json")


async def publish_global_news(news) -> int:
    return await manager.broadcast({
        "event": "global_news_created",
        "data": {"news": news_payload(news)},
    })


async def notifications_websocket(websocket: WebSocket) -> None:
    token = websocket.cookies.get("users_access_token")
    async with async_session() as db:
        try:
            user = await get_user_from_token(token, db)
        except Exception:
            await websocket.close(code=1008, reason="Authentication required")
            return

    await manager.connect(user.id, websocket)
    await manager.send(websocket, {"event": "connection_ready", "data": {"user_id": user.id}})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(user.id, websocket)

