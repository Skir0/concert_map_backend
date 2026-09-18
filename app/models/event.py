from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Double, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.artist import Artist
    from app.models.group import Group


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    kudago_id: Mapped[int] = mapped_column(unique=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    title: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    place_name: Mapped[str] = mapped_column(Text)
    latitude: Mapped[float] = mapped_column(Double)
    longitude: Mapped[float] = mapped_column(Double)
    event_url: Mapped[str] = mapped_column(Text)

    artist: Mapped[Artist] = relationship(back_populates="events")
    groups: Mapped[list[Group]] = relationship(back_populates="event")
    applications: Mapped[list[Application]] = relationship(back_populates="event")
