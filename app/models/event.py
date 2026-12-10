from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Double, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.group import Group
    from app.models.news import News
    from app.models.event_subscription import EventSubscription
    from app.models.user import User


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    timepad_id: Mapped[int] = mapped_column(
        unique=True,
        nullable=False
    )

    artist_name: Mapped[str | None] = mapped_column(Text, nullable=True)

    title: Mapped[str] = mapped_column(
        nullable=False
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    place_name: Mapped[str | None] = mapped_column(Text, nullable=True)

    city: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)

    latitude: Mapped[float | None] = mapped_column(Double, nullable=True)

    longitude: Mapped[float | None] = mapped_column(Double, nullable=True)

    event_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    groups: Mapped[list[Group]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    applications: Mapped[list[Application]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    subscriptions: Mapped[list[EventSubscription]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    news: Mapped[list[News]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    event_admins: Mapped[list[User]] = relationship(
        secondary="event_admin_events",
        back_populates="managed_events",
    )
