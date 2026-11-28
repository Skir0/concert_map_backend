from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_role
from app.db.database import get_db
from app.models.support import SupportChatStatus, SupportMessage
from app.models.user import User
from app.schemas.support import (
    AdminChatPage, AdminChatResponse, ChatAssigneeUpdate, ChatClose, ChatCreate,
    ChatPage, ChatStatusUpdate, MessagePage, SupportChatResponse, SupportMessageResponse,
    SupportUserResponse,
)
from app.services.support import (
    assign_admin, change_status, create_or_get_chat, get_chat_for_access,
    list_admin_chats, list_messages, list_user_chats, send_message,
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
    return chat


@router.get("/chats", response_model=ChatPage)
async def get_user_chats(
    status_filter: SupportChatStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, next_cursor = await list_user_chats(db, user, status_filter, limit, cursor)
    return {"items": items, "next_cursor": next_cursor}


@router.get("/chats/{chat_id}", response_model=SupportChatResponse)
async def get_chat(
    chat_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_chat_for_access(db, chat_id, user)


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
    return await change_status(db, user, chat_id, SupportChatStatus.CLOSED)


@admin_router.get("/chats", response_model=AdminChatPage)
async def get_admin_chats(
    status_filter: SupportChatStatus | None = Query(default=None, alias="status"),
    assigned_admin_id: int | None = Query(default=None, gt=0),
    user_query: str | None = Query(default=None, alias="user_query", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    items, next_cursor = await list_admin_chats(
        db, status_filter, assigned_admin_id, user_query, limit, cursor
    )
    return {"items": [admin_chat_response(item) for item in items], "next_cursor": next_cursor}


@admin_router.get("/chats/{chat_id}", response_model=AdminChatResponse)
async def get_admin_chat(chat_id: int, db: AsyncSession = Depends(get_db)):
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
    return await change_status(db, admin, chat_id, data.status)


@admin_router.patch("/chats/{chat_id}/assignee", response_model=SupportChatResponse)
async def update_chat_assignee(
    chat_id: int,
    data: ChatAssigneeUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await assign_admin(db, admin, chat_id, data.admin_id)
