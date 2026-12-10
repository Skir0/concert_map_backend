from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.user import User


class EventSubscription(Base):
    __tablename__ = "event_subscriptions"
    __table_args__ = (
        UniqueConstraint("event_id", "user_id", name="uq_event_subscriptions_event_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    event: Mapped[Event] = relationship(back_populates="subscriptions")
    user: Mapped[User] = relationship(back_populates="event_subscriptions")
