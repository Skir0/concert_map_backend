from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, selectinload

from app.models.rbac import AdminAuditLog, Role, user_roles
from app.models.support import SupportChat, SupportChatStatus, SupportMessage, SupportChatRead
from app.models.user import User
from app.schemas.support import ChatCreate
from app.services.support_crypto import encrypt_message

logger = logging.getLogger(__name__)


ALLOWED_STATUS_TRANSITIONS: dict[SupportChatStatus, set[SupportChatStatus]] = {
    SupportChatStatus.OPEN: {SupportChatStatus.IN_PROGRESS, SupportChatStatus.CLOSED},
    SupportChatStatus.IN_PROGRESS: {
        SupportChatStatus.WAITING_USER,
        SupportChatStatus.WAITING_ADMIN,
        SupportChatStatus.CLOSED,
    },
    SupportChatStatus.WAITING_USER: {SupportChatStatus.IN_PROGRESS, SupportChatStatus.CLOSED},
    SupportChatStatus.WAITING_ADMIN: {SupportChatStatus.IN_PROGRESS, SupportChatStatus.CLOSED},
    SupportChatStatus.CLOSED: set(),
}


def encode_cursor(value: tuple[datetime, int]) -> str:
    payload = {"created_at": value[0].isoformat(), "id": value[1]}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def decode_cursor(value: str | None) -> tuple[datetime, int] | None:
    if not value:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(value.encode()).decode())
        return datetime.fromisoformat(payload["created_at"]), int(payload["id"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid cursor") from exc


def message_cursor(message: SupportMessage) -> str:
    return encode_cursor((message.created_at, message.id))


async def is_admin(db: AsyncSession, user_id: int) -> bool:
    return await db.scalar(
        select(Role.id)
        .join(user_roles, user_roles.c.role_id == Role.id)
        .where(user_roles.c.user_id == user_id, Role.name == "admin")
        .limit(1)
    ) is not None


async def get_chat_for_access(
    db: AsyncSession, chat_id: int, user: User, *, lock: bool = False
) -> SupportChat:
    query = select(SupportChat).where(SupportChat.id == chat_id)
    if lock:
        query = query.with_for_update()
    chat = await db.scalar(query)
    if chat is None:
        raise HTTPException(status_code=404, detail="Support chat not found")
    if chat.user_id != user.id and not await is_admin(db, user.id):
        logger.warning("Access denied: user_id=%s to support chat %s", user.id, chat_id)
        raise HTTPException(status_code=403, detail="Access denied for this chat")
    return chat


async def create_or_get_chat(db: AsyncSession, user: User, data: ChatCreate) -> tuple[SupportChat, bool]:
    existing = await db.scalar(
        select(SupportChat)
        .where(SupportChat.user_id == user.id)
        .order_by(desc(func.coalesce(SupportChat.last_message_at, SupportChat.created_at)), desc(SupportChat.id))
    )
    if existing is not None:
        return existing, False

    chat = SupportChat(user_id=user.id, subject=data.subject, status=SupportChatStatus.OPEN)
    db.add(chat)
    try:
        await db.commit()
    except IntegrityError:
        # Две вкладки могут одновременно создать чат. Частичный unique index —
        # окончательная защита; после rollback проигравшей транзакции читаем
        # и возвращаем чат-победитель вместо ошибки дубликата.
        await db.rollback()
        existing = await db.scalar(
            select(SupportChat)
            .where(SupportChat.user_id == user.id)
            .order_by(desc(func.coalesce(SupportChat.last_message_at, SupportChat.created_at)), desc(SupportChat.id))
        )
        if existing is None:
            raise
        return existing, False
    await db.refresh(chat)
    return chat, True


async def get_chat_read_info(db: AsyncSession, chat: SupportChat, reader_id: int) -> tuple[int | None, int]:
    cursor = await db.scalar(
        select(SupportChatRead.last_read_message_id).where(
            SupportChatRead.chat_id == chat.id,
            SupportChatRead.user_id == reader_id,
        )
    )
    unread = await db.scalar(
        select(func.count(SupportMessage.id)).where(
            SupportMessage.chat_id == chat.id,
            SupportMessage.sender_id != reader_id,
            SupportMessage.id > (cursor or 0),
        )
    )
    return cursor, int(unread or 0)


async def attach_chat_read_info(db: AsyncSession, chat: SupportChat, reader_id: int) -> SupportChat:
    last_read_message_id, unread_count = await get_chat_read_info(db, chat, reader_id)
    setattr(chat, "last_read_message_id", last_read_message_id)
    setattr(chat, "unread_count", unread_count)
    return chat


async def mark_chat_read(
    db: AsyncSession,
    user: User,
    chat_id: int,
    last_read_message_id: int | None,
) -> SupportChatRead:
    chat = await get_chat_for_access(db, chat_id, user, lock=True)
    latest_id = await db.scalar(
        select(func.max(SupportMessage.id)).where(SupportMessage.chat_id == chat.id)
    )
    target_id = int(latest_id or 0) if last_read_message_id is None else int(last_read_message_id)
    if target_id < 0:
        raise HTTPException(status_code=422, detail="Invalid read cursor")
    if target_id > int(latest_id or 0):
        raise HTTPException(status_code=422, detail="Read cursor is beyond the latest message")
    if target_id > 0:
        belongs = await db.scalar(
            select(SupportMessage.id).where(
                SupportMessage.chat_id == chat.id,
                SupportMessage.id == target_id,
            ).limit(1)
        )
        if belongs is None:
            raise HTTPException(status_code=422, detail="Read cursor does not belong to this chat")

    read = await db.scalar(
        select(SupportChatRead).where(
            SupportChatRead.chat_id == chat.id,
            SupportChatRead.user_id == user.id,
        ).with_for_update()
    )
    now = datetime.now(timezone.utc)
    if read is None:
        read = SupportChatRead(
            chat_id=chat.id,
            user_id=user.id,
            last_read_message_id=target_id,
            updated_at=now,
        )
        db.add(read)
    else:
        read.last_read_message_id = max(read.last_read_message_id, target_id)
        read.updated_at = now
    await db.commit()
    await db.refresh(read)
    return read


async def list_user_chats(
    db: AsyncSession, user: User, status_filter: SupportChatStatus | None, limit: int, cursor: str | None
) -> tuple[list[SupportChat], str | None]:
    query = select(SupportChat).where(SupportChat.user_id == user.id)
    if status_filter is not None:
        query = query.where(SupportChat.status == status_filter)
    activity = func.coalesce(SupportChat.last_message_at, SupportChat.created_at)
    decoded = decode_cursor(cursor)
    if decoded:
        activity_at, chat_id = decoded
        query = query.where(
            or_(activity < activity_at,
                and_(activity == activity_at, SupportChat.id < chat_id))
        )
    query = query.order_by(desc(activity), desc(SupportChat.id)).limit(limit + 1)
    rows = list((await db.scalars(query)).all())
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = encode_cursor((last.last_message_at or last.created_at, last.id))
    return rows[:limit], next_cursor


async def list_admin_chats(
    db: AsyncSession,
    reader_id: int | None,
    status_filter: SupportChatStatus | None,
    assigned_admin_id: int | None,
    user_query: str | None,
    limit: int,
    cursor: str | None,
) -> tuple[list[SupportChat], str | None]:
    query = (
        select(SupportChat)
        .join(SupportChat.user)
        .options(contains_eager(SupportChat.user), selectinload(SupportChat.assigned_admin))
    )
    if status_filter is not None:
        query = query.where(SupportChat.status == status_filter)
    if assigned_admin_id is not None:
        query = query.where(SupportChat.assigned_admin_id == assigned_admin_id)
    if user_query:
        pattern = f"%{user_query.strip()}%"
        query = query.where(or_(User.name.ilike(pattern), User.email.ilike(pattern)))
    activity = func.coalesce(SupportChat.last_message_at, SupportChat.created_at)
    decoded = decode_cursor(cursor)
    if decoded:
        activity_at, chat_id = decoded
        query = query.where(
            or_(activity < activity_at,
                and_(activity == activity_at, SupportChat.id < chat_id))
        )
    query = query.order_by(desc(activity), desc(SupportChat.id)).limit(limit + 1)
    rows = list((await db.scalars(query)).unique().all())
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = encode_cursor((last.last_message_at or last.created_at, last.id))
    items = rows[:limit]
    if reader_id is not None:
        items = [await attach_chat_read_info(db, item, reader_id) for item in items]
    return items, next_cursor


async def list_messages(
    db: AsyncSession, chat: SupportChat, limit: int, cursor: str | None
) -> tuple[list[SupportMessage], str | None]:
    query = select(SupportMessage).where(SupportMessage.chat_id == chat.id)
    decoded = decode_cursor(cursor)
    if decoded:
        created_at, message_id = decoded
        query = query.where(
            or_(SupportMessage.created_at < created_at,
                and_(SupportMessage.created_at == created_at, SupportMessage.id < message_id))
        )
    query = query.order_by(desc(SupportMessage.created_at), desc(SupportMessage.id)).limit(limit + 1)
    rows = list((await db.scalars(query)).all())
    next_cursor = message_cursor(rows[limit - 1]) if len(rows) > limit else None
    return rows[:limit], next_cursor


async def get_message_by_client_id(
    db: AsyncSession, chat_id: int, sender_id: int, client_message_id: UUID
) -> SupportMessage | None:
    return await db.scalar(
        select(SupportMessage).where(
            SupportMessage.chat_id == chat_id,
            SupportMessage.sender_id == sender_id,
            SupportMessage.client_message_id == client_message_id,
        )
    )


async def send_message(
    db: AsyncSession,
    user: User,
    chat_id: int,
    client_message_id: UUID,
    body: str,
) -> tuple[SupportMessage, SupportChat, bool]:
    # Блокируем строку чата, чтобы параллельные отправители последовательно
    # обновляли порядок сообщений, status и last_message_at. Уникальный client id
    # обрабатывает повторы после сетевых retry.
    chat = await get_chat_for_access(db, chat_id, user, lock=True)
    body = body.strip()
    if not body or len(body) > 4000:
        raise HTTPException(status_code=422, detail="Message body must contain 1 to 4000 characters")
    if chat.status == SupportChatStatus.CLOSED:
        chat.status = (
            SupportChatStatus.WAITING_ADMIN
            if chat.user_id == user.id
            else SupportChatStatus.WAITING_USER
        )
        chat.closed_at = None

    existing = await get_message_by_client_id(db, chat.id, user.id, client_message_id)
    if existing is not None:
        await db.commit()
        await db.refresh(chat)
        return existing, chat, False

    now = datetime.now(timezone.utc)
    ciphertext, key_version = encrypt_message(body, chat.id, client_message_id)
    message = SupportMessage(
        chat_id=chat.id,
        sender_id=user.id,
        client_message_id=client_message_id,
        ciphertext=ciphertext,
        key_version=key_version,
        created_at=now,
    )
    db.add(message)
    chat.last_message_at = now
    chat.updated_at = now
    if chat.user_id == user.id:
        if chat.status in {SupportChatStatus.OPEN, SupportChatStatus.WAITING_USER}:
            chat.status = SupportChatStatus.WAITING_ADMIN
    elif chat.status in {SupportChatStatus.OPEN, SupportChatStatus.WAITING_ADMIN}:
        chat.status = SupportChatStatus.WAITING_USER
    try:
        await db.commit()
    except IntegrityError:
        # Повторная отправка может конкурировать с запросом с тем же client id.
        # Ошибку вставки безопасно трактовать как подтверждение существующей строки.
        await db.rollback()
        chat = await get_chat_for_access(db, chat_id, user)
        existing = await get_message_by_client_id(db, chat.id, user.id, client_message_id)
        if existing is None:
            raise
        return existing, chat, False
    await db.refresh(message)
    await db.refresh(chat)
    return message, chat, True


async def change_status(db: AsyncSession, admin: User, chat_id: int, new_status: SupportChatStatus) -> SupportChat:
    chat = await get_chat_for_access(db, chat_id, admin, lock=True)
    if new_status == chat.status:
        return chat
    if new_status not in ALLOWED_STATUS_TRANSITIONS[chat.status]:
        raise HTTPException(status_code=409, detail="Invalid chat status transition")
    before = {"status": chat.status.value}
    chat.status = new_status
    chat.closed_at = datetime.now(timezone.utc) if new_status == SupportChatStatus.CLOSED else None
    db.add(AdminAuditLog(
        actor_user_id=admin.id, action="update_status", entity_type="support_chat", entity_id=chat.id,
        before=before, after={"status": new_status.value},
    ))
    await db.commit()
    await db.refresh(chat)
    return chat


async def assign_admin(db: AsyncSession, admin: User, chat_id: int, assignee_id: int | None) -> SupportChat:
    chat = await get_chat_for_access(db, chat_id, admin, lock=True)
    if assignee_id is not None:
        assignee = await db.get(User, assignee_id)
        if assignee is None or not await is_admin(db, assignee_id):
            raise HTTPException(status_code=422, detail="Assignee must be an administrator")
    before = {"assigned_admin_id": chat.assigned_admin_id}
    chat.assigned_admin_id = assignee_id
    db.add(AdminAuditLog(
        actor_user_id=admin.id, action="assign", entity_type="support_chat", entity_id=chat.id,
        before=before, after={"assigned_admin_id": assignee_id},
    ))
    await db.commit()
    await db.refresh(chat)
    return chat
