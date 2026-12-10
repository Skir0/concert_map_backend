from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Integer, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.event import Event
    from app.models.event_submission import EventSubmission
    from app.models.event_subscription import EventSubscription
    from app.models.news import News
    from app.models.rbac import Role, event_admin_events
    from app.models.user_experience_log import UserExperienceLog


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    avatar_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    virify: Mapped[bool] = mapped_column(default=False, server_default=false())
    auth_version: Mapped[int] = mapped_column(default=0, server_default="0")
    experience_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    applications: Mapped[list[Application]] = relationship(
        back_populates="user"
    )
    event_subscriptions: Mapped[list[EventSubscription]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    event_submissions: Mapped[list[EventSubmission]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="EventSubmission.user_id",
    )
    reviewed_event_submissions: Mapped[list[EventSubmission]] = relationship(
        foreign_keys="EventSubmission.reviewed_by_admin_id",
        back_populates="reviewer",
    )
    created_news: Mapped[list[News]] = relationship(
        back_populates="event_admin",
        passive_deletes=True,
    )
    experience_logs: Mapped[list[UserExperienceLog]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    roles: Mapped[list[Role]] = relationship(
        secondary="user_roles", back_populates="users"
    )
    managed_events: Mapped[list[Event]] = relationship(
        secondary="event_admin_events",
        back_populates="event_admins",
    )

    @property
    def avatar_url(self) -> str | None:
        from app.core.config import settings

        if not self.avatar_key:
            return None
        base = settings.avatar_base_url or f"{settings.base_url.rstrip('/')}/media/avatars"
        return f"{base.rstrip('/')}/{self.avatar_key}"
