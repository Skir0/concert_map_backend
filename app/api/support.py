from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status, Body
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_role
from app.db.database import get_db
from app.models.support import SupportChatStatus, SupportMessage
from app.models.user import User
from app.schemas.support import (
    AdminChatPage, AdminChatResponse, ChatAssigneeUpdate, ChatClose, ChatCreate,
    ChatPage, ChatReadResponse, ChatReadUpdate, ChatStatusUpdate, MessagePage, SupportChatResponse, SupportMessageResponse,
    SupportUserResponse,
)
from app.services.support import (
    assign_admin, attach_chat_read_info, change_status, create_or_get_chat, get_chat_for_access,
    list_admin_chats, list_messages, list_user_chats, mark_chat_read, send_message,
)
from app.services.support_crypto import decrypt_message


router = APIRouter(prefix="/api/support", tags=["Support"])
admin_router = APIRouter(
    prefix="/api/support/admin",
    tags=["Support Admin"],
    dependencies=[Depends(require_role("admin"))],
)


def message_response(message: SupportMessage, chat_user_id: int) -> SupportMessageResponse:
    if message.ciphertext:
        body = decrypt_message(
            message.ciphertext,
            message.key_version,
            message.chat_id,
            message.client_message_id,
        )
    else:
        # Compatibility with non-persisted SupportMessage objects used by old tests.
        body = message.body or ""
    return SupportMessageResponse(
        id=message.id,
        chat_id=message.chat_id,
        sender_id=message.sender_id,
        sender_type="user" if message.sender_id == chat_user_id else "admin",
        client_message_id=message.client_message_id,
        body=body,
        created_at=message.created_at,
    )


def admin_chat_response(chat) -> AdminChatResponse:
    return AdminChatResponse(
        **SupportChatResponse.model_validate(chat).model_dump(),
        user=SupportUserResponse.model_validate(chat.user),
        assigned_admin=(SupportUserResponse.model_validate(chat.assigned_admin)
                        if chat.assigned_admin is not None else None),
    )


@router.post("/chats", response_model=SupportChatResponse)
async def create_chat(
    data: ChatCreate,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chat, created = await create_or_get_chat(db, user, data)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await attach_chat_read_info(db, chat, user.id)


@router.get("/chats", response_model=ChatPage)
async def get_user_chats(
    status_filter: SupportChatStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, next_cursor = await list_user_chats(db, user, status_filter, limit, cursor)
    items = [await attach_chat_read_info(db, item, user.id) for item in items]
    return {"items": items, "next_cursor": next_cursor}


@router.get("/chats/{chat_id}", response_model=SupportChatResponse)
async def get_chat(
    chat_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chat = await get_chat_for_access(db, chat_id, user)
    return await attach_chat_read_info(db, chat, user.id)


@router.get("/chats/{chat_id}/messages", response_model=MessagePage)
async def get_chat_messages(
    chat_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    before: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chat = await get_chat_for_access(db, chat_id, user)
    items, next_cursor = await list_messages(db, chat, limit, before)
    return {
        "items": [message_response(item, chat.user_id) for item in items],
        "next_cursor": next_cursor,
    }


@router.post("/chats/{chat_id}/close", response_model=SupportChatResponse)
async def close_chat(
    chat_id: int,
    data: ChatClose,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chat = await get_chat_for_access(db, chat_id, user)
    if chat.user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the chat owner can close the chat")
    changed = await change_status(db, user, chat_id, SupportChatStatus.CLOSED)
    changed = await attach_chat_read_info(db, changed, user.id)
    from app.api.support_ws import manager
    await manager.broadcast_chat(chat_id, {"event": "chat_status_updated", "data": {"chat_id": chat_id, "status": changed.status.value}})
    await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat_id": chat_id, "status": changed.status.value}})
    return changed


@router.post("/chats/{chat_id}/read", response_model=ChatReadResponse)
async def mark_support_chat_read(
    chat_id: int,
    data: ChatReadUpdate | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    read = await mark_chat_read(db, user, chat_id, data.last_read_message_id if data is not None else None)
    from app.api.support_ws import manager
    payload = {
        "chat_id": read.chat_id,
        "user_id": read.user_id,
        "last_read_message_id": read.last_read_message_id,
        "updated_at": read.updated_at.isoformat(),
    }
    await manager.broadcast_chat(chat_id, {"event": "read_updated", "data": payload})
    await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat_id": chat_id, "read": payload}})
    return ChatReadResponse(
        chat_id=read.chat_id,
        user_id=read.user_id,
        last_read_message_id=read.last_read_message_id,
        updated_at=read.updated_at,
    )


@admin_router.post("/chats/{chat_id}/read", response_model=ChatReadResponse)
async def mark_admin_support_chat_read(
    chat_id: int,
    data: ChatReadUpdate | None = Body(default=None),
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    read = await mark_chat_read(db, admin, chat_id, data.last_read_message_id if data is not None else None)
    from app.api.support_ws import manager
    payload = {
        "chat_id": read.chat_id,
        "user_id": read.user_id,
        "last_read_message_id": read.last_read_message_id,
        "updated_at": read.updated_at.isoformat(),
    }
    await manager.broadcast_chat(chat_id, {"event": "read_updated", "data": payload})
    await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat_id": chat_id, "read": payload}})
    return ChatReadResponse(
        chat_id=read.chat_id,
        user_id=read.user_id,
        last_read_message_id=read.last_read_message_id,
        updated_at=read.updated_at,
    )


@admin_router.get("/chats", response_model=AdminChatPage)
async def get_admin_chats(
    status_filter: SupportChatStatus | None = Query(default=None, alias="status"),
    assigned_admin_id: int | None = Query(default=None, gt=0),
    user_query: str | None = Query(default=None, alias="user_query", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, next_cursor = await list_admin_chats(
        db, admin.id, status_filter, assigned_admin_id, user_query, limit, cursor
    )
    return {"items": [admin_chat_response(item) for item in items], "next_cursor": next_cursor}


@admin_router.get("/chats/{chat_id}", response_model=AdminChatResponse)
async def get_admin_chat(chat_id: int, admin: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.support import SupportChat

    chat = await db.scalar(
        select(SupportChat)
        .options(selectinload(SupportChat.user), selectinload(SupportChat.assigned_admin))
        .where(SupportChat.id == chat_id)
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Support chat not found")
    await attach_chat_read_info(db, chat, admin.id)
    return admin_chat_response(chat)


@admin_router.get("/chats/{chat_id}/messages", response_model=MessagePage)
async def get_admin_chat_messages(
    chat_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    before: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.support import SupportChat

    chat = await db.scalar(select(SupportChat).where(SupportChat.id == chat_id))
    if chat is None:
        raise HTTPException(status_code=404, detail="Support chat not found")
    items, next_cursor = await list_messages(db, chat, limit, before)
    return {"items": [message_response(item, chat.user_id) for item in items], "next_cursor": next_cursor}


@admin_router.patch("/chats/{chat_id}/status", response_model=SupportChatResponse)
async def update_chat_status(
    chat_id: int,
    data: ChatStatusUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    changed = await change_status(db, admin, chat_id, data.status)
    changed = await attach_chat_read_info(db, changed, admin.id)
    from app.api.support_ws import manager
    chat_payload = {
        "id": changed.id,
        "user_id": changed.user_id,
        "assigned_admin_id": changed.assigned_admin_id,
        "status": changed.status.value,
        "subject": changed.subject,
        "last_message_at": changed.last_message_at.isoformat() if changed.last_message_at else None,
        "closed_at": changed.closed_at.isoformat() if changed.closed_at else None,
        "created_at": changed.created_at.isoformat(),
        "updated_at": changed.updated_at.isoformat(),
    }
    await manager.broadcast_chat(chat_id, {"event": "chat_status_updated", "data": {"chat": chat_payload}})
    await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat": chat_payload}})
    return changed


@admin_router.patch("/chats/{chat_id}/assignee", response_model=SupportChatResponse)
async def update_chat_assignee(
    chat_id: int,
    data: ChatAssigneeUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    changed = await assign_admin(db, admin, chat_id, data.admin_id)
    changed = await attach_chat_read_info(db, changed, admin.id)
    from app.api.support_ws import manager
    chat_payload = {
        "id": changed.id,
        "user_id": changed.user_id,
        "assigned_admin_id": changed.assigned_admin_id,
        "status": changed.status.value,
        "subject": changed.subject,
        "last_message_at": changed.last_message_at.isoformat() if changed.last_message_at else None,
        "closed_at": changed.closed_at.isoformat() if changed.closed_at else None,
        "created_at": changed.created_at.isoformat(),
        "updated_at": changed.updated_at.isoformat(),
    }
    await manager.broadcast_chat(chat_id, {"event": "chat_updated", "data": {"chat": chat_payload}})
    await manager.broadcast_admin({"event": "support_chat_updated", "data": {"chat": chat_payload}})
    return changed
