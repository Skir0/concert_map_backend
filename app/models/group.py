from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.event import Event


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    concert_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    purpose: Mapped[str] = mapped_column(Text)
    departure_city: Mapped[str | None] = mapped_column(Text)
    transport: Mapped[str | None] = mapped_column(Text)
    company_style: Mapped[str] = mapped_column(Text)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_invite_url: Mapped[str | None] = mapped_column(Text)

    event: Mapped[Event] = relationship(back_populates="groups")
    applications: Mapped[list[Application]] = relationship(back_populates="group")
