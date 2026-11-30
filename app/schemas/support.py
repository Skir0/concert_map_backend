from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

from app.models.support import SupportChatStatus


NonEmptySubject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MessageBody = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class CursorPage(BaseModel):
    next_cursor: str | None = None


class ChatCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: NonEmptySubject | None = None


class ChatStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: SupportChatStatus


class ChatAssigneeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_id: int | None = Field(default=None, gt=0)


class ChatClose(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)


class SupportMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chat_id: int
    sender_id: int
    sender_type: str
    client_message_id: UUID
    body: str
    created_at: datetime


class SupportChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    assigned_admin_id: int | None
    status: SupportChatStatus
    subject: str | None
    last_message_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    last_read_message_id: int | None = None
    unread_count: int = 0


class SupportUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None


class AdminChatResponse(SupportChatResponse):
    user: SupportUserResponse
    assigned_admin: SupportUserResponse | None = None


class ChatPage(CursorPage):
    items: list[SupportChatResponse]


class AdminChatPage(CursorPage):
    items: list[AdminChatResponse]


class MessagePage(CursorPage):
    items: list[SupportMessageResponse]


class WSEvent(StrEnum):
    JOIN_CHAT = "join_chat"
    LEAVE_CHAT = "leave_chat"
    SEND_MESSAGE = "send_message"
    SYNC = "sync"
    MARK_READ = "mark_read"


class WSMessageData(BaseModel):
    chat_id: int
    client_message_id: UUID
    body: MessageBody


class WSInboundEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: WSEvent
    request_id: str | None = Field(default=None, max_length=100)
    data: dict


class ChatReadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    last_read_message_id: int | None = Field(default=None, ge=0)


class ChatReadResponse(BaseModel):
    chat_id: int
    user_id: int
    last_read_message_id: int
    updated_at: datetime
