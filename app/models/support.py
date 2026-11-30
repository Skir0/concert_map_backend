from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, LargeBinary, Text, UniqueConstraint, func, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.user import User


class SupportChatStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_USER = "waiting_user"
    WAITING_ADMIN = "waiting_admin"
    CLOSED = "closed"


class SupportChat(Base):
    __tablename__ = "support_chats"
    __table_args__ = (
        Index("ix_support_chats_user_status", "user_id", "status"),
        Index(
            "ix_support_chats_status_last_message",
            "status", "last_message_at", "id",
        ),
        Index("ix_support_chats_assigned_admin_status", "assigned_admin_id", "status"),
        Index("ix_support_chats_created_at", "created_at", "id"),
        Index("ix_support_chats_activity", text("COALESCE(last_message_at, created_at)"), "id"),
        Index(
            "uq_support_one_active_chat_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status <> 'closed'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[SupportChatStatus] = mapped_column(
        SAEnum(
            SupportChatStatus,
            name="support_chat_status",
            native_enum=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=SupportChatStatus.OPEN,
        server_default=SupportChatStatus.OPEN.value,
    )
    subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    assigned_admin: Mapped[User | None] = relationship(foreign_keys=[assigned_admin_id])
    messages: Mapped[list[SupportMessage]] = relationship(
        back_populates="chat", cascade="all, delete-orphan", order_by="SupportMessage.id"
    )


class SupportChatRead(Base):
    __tablename__ = "support_chat_reads"
    __table_args__ = (
        Index("ix_support_chat_reads_user", "user_id", "updated_at"),
    )

    chat_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("support_chats.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    last_read_message_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SupportMessage(Base):
    __tablename__ = "support_messages"
    __table_args__ = (
        UniqueConstraint(
            "chat_id", "sender_id", "client_message_id",
            name="uq_support_message_client_id",
        ),
        Index("ix_support_messages_chat_created", "chat_id", "created_at", "id"),
        Index("ix_support_messages_sender", "sender_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chat_id: Mapped[int] = mapped_column(
        ForeignKey("support_chats.id", ondelete="CASCADE"), nullable=False
    )
    sender_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    client_message_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    key_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chat: Mapped[SupportChat] = relationship(back_populates="messages")
    sender: Mapped[User] = relationship()

    # Compatibility only for tests/short-lived in-memory objects. This is not
    # mapped to a database column and must not be used for persisted messages.
    _legacy_body: ClassVar[str | None] = None

    @property
    def body(self) -> str | None:
        return self._legacy_body

    @body.setter
    def body(self, value: str) -> None:
        self._legacy_body = value
