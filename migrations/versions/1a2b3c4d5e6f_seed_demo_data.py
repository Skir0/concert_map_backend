"""Seed development demo data.

Revision ID: 1a2b3c4d5e6f
Revises: 0e0fe25d2139
"""

from datetime import datetime, timedelta, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert as pg_insert


revision: str = "1a2b3c4d5e6f"
down_revision: Union[str, Sequence[str], None] = "0e0fe25d2139"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ADMIN_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$IX08ZRVOLyKkllVUVCb9SQ$"
    "nBUoOe7ICqC0ZW737AYGopJ1vm371DwdwKTcWZ418aQ"
)
USER_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$qi6mOGLTMOZGJ2RU9ByeHw$"
    "zdSvoKG7yELR5Cg/rkJCAaVSs0sIq3y/8IBoU+xXt54"
)
EVENT_ADMIN_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$U2tSpq/fQOKTOpj+Szx0gw$"
    "bNIhkQb4vj49wtxtPxFrNw4GUwamNd3hdbsy4KnriyY"
)


def _user_id(bind, email: str) -> int:
    return bind.execute(
        sa.text("SELECT id FROM users WHERE email = :email"), {"email": email}
    ).scalar_one()


def _role_id(bind, name: str) -> int:
    return bind.execute(
        sa.text("SELECT id FROM roles WHERE name = :name"), {"name": name}
    ).scalar_one()


def _event_id(bind, kudago_id: int) -> int:
    return bind.execute(
        sa.text("SELECT id FROM events WHERE kudago_id = :kudago_id"),
        {"kudago_id": kudago_id},
    ).scalar_one()


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.now(timezone.utc)

    users = sa.table(
        "users",
        sa.column("name", sa.Text),
        sa.column("age", sa.Integer),
        sa.column("city", sa.Text),
        sa.column("email", sa.Text),
        sa.column("password_hash", sa.Text),
        sa.column("virify", sa.Boolean),
        sa.column("experience_points", sa.Integer),
    )
    bind.execute(
        pg_insert(users).values(
            [
                {
                    "name": "Demo Admin",
                    "age": 30,
                    "city": "Минск",
                    "email": "admin@example.com",
                    "password_hash": ADMIN_PASSWORD_HASH,
                    "virify": True,
                    "experience_points": 0,
                },
                {
                    "name": "Demo User",
                    "age": 25,
                    "city": "Минск",
                    "email": "user@example.com",
                    "password_hash": USER_PASSWORD_HASH,
                    "virify": True,
                    "experience_points": 10,
                },
                {
                    "name": "Demo Event Admin",
                    "age": 28,
                    "city": "Варшава",
                    "email": "event-admin@example.com",
                    "password_hash": EVENT_ADMIN_PASSWORD_HASH,
                    "virify": True,
                    "experience_points": 0,
                },
            ]
        ).on_conflict_do_nothing(index_elements=[users.c.email])
    )

    user_roles = sa.table(
        "user_roles", sa.column("user_id", sa.Integer), sa.column("role_id", sa.Integer)
    )
    role_ids = {name: _role_id(bind, name) for name in ("user", "admin", "event-admin")}
    account_ids = {
        "admin": _user_id(bind, "admin@example.com"),
        "user": _user_id(bind, "user@example.com"),
        "event_admin": _user_id(bind, "event-admin@example.com"),
    }
    for user_key, role_name in (
        ("admin", "admin"),
        ("user", "user"),
        ("event_admin", "user"),
        ("event_admin", "event-admin"),
    ):
        bind.execute(
            pg_insert(user_roles)
            .values(user_id=account_ids[user_key], role_id=role_ids[role_name])
            .on_conflict_do_nothing()
        )

    events = sa.table(
        "events",
        sa.column("kudago_id", sa.Integer),
        sa.column("artist_name", sa.Text),
        sa.column("title", sa.Text),
        sa.column("starts_at", sa.DateTime(timezone=True)),
        sa.column("place_name", sa.Text),
        sa.column("city", sa.Text),
        sa.column("latitude", sa.Float),
        sa.column("longitude", sa.Float),
        sa.column("event_url", sa.Text),
    )
    bind.execute(
        pg_insert(events)
        .values(
            [
                {
                    "kudago_id": 990001,
                    "artist_name": "Demo Band",
                    "title": "Demo Concert Minsk",
                    "starts_at": now + timedelta(days=30),
                    "place_name": "Minsk Arena",
                    "city": "Минск",
                    "latitude": 53.9356,
                    "longitude": 27.4860,
                    "event_url": "https://example.com/events/demo-minsk",
                },
                {
                    "kudago_id": 990002,
                    "artist_name": "Demo Orchestra",
                    "title": "Demo Concert Warsaw",
                    "starts_at": now + timedelta(days=45),
                    "place_name": "Progresja",
                    "city": "Варшава",
                    "latitude": 52.2483,
                    "longitude": 20.9637,
                    "event_url": "https://example.com/events/demo-warsaw",
                },
            ]
        )
        .on_conflict_do_nothing(index_elements=[events.c.kudago_id])
    )
    minsk_event_id = _event_id(bind, 990001)
    warsaw_event_id = _event_id(bind, 990002)

    groups = sa.table(
        "groups",
        sa.column("event_id", sa.Integer),
        sa.column("departure_city", sa.Text),
        sa.column("shared_accommodation", sa.Boolean),
        sa.column("average_age", sa.Text),
        sa.column("telegram_invite_url", sa.Text),
        sa.column("current_people_count", sa.Integer),
        sa.column("max_people_count", sa.Integer),
    )
    for event_id, city, age, invite in (
        (minsk_event_id, "Минск", "25-35", "https://t.me/demo-minsk-group"),
        (warsaw_event_id, "Варшава", "25-35", "https://t.me/demo-warsaw-group"),
    ):
        existing_group = bind.execute(
            sa.text(
                "SELECT id FROM groups "
                "WHERE event_id = :event_id AND telegram_invite_url = :invite"
            ),
            {"event_id": event_id, "invite": invite},
        ).scalar_one_or_none()
        if existing_group is None:
            bind.execute(
                pg_insert(groups).values(
                    event_id=event_id,
                    departure_city=city,
                    shared_accommodation=False,
                    average_age=age,
                    telegram_invite_url=invite,
                    current_people_count=1,
                    max_people_count=20,
                )
            )

    group_ids = dict(
        bind.execute(
            sa.text(
                "SELECT event_id, id FROM groups "
                "WHERE telegram_invite_url IN "
                "('https://t.me/demo-minsk-group', 'https://t.me/demo-warsaw-group')"
            )
        ).all()
    )
    applications = sa.table(
        "applications",
        sa.column("event_id", sa.Integer),
        sa.column("user_id", sa.Integer),
        sa.column("group_id", sa.Integer),
    )
    bind.execute(
        pg_insert(applications)
        .values(
            [
                {
                    "event_id": minsk_event_id,
                    "user_id": account_ids["user"],
                    "group_id": group_ids[minsk_event_id],
                },
                {
                    "event_id": warsaw_event_id,
                    "user_id": account_ids["event_admin"],
                    "group_id": group_ids[warsaw_event_id],
                },
            ]
        )
        .on_conflict_do_nothing(constraint="uq_applications_event_user")
    )

    event_admin_events = sa.table(
        "event_admin_events",
        sa.column("user_id", sa.Integer),
        sa.column("event_id", sa.Integer),
    )
    bind.execute(
        pg_insert(event_admin_events)
        .values(user_id=account_ids["event_admin"], event_id=minsk_event_id)
        .on_conflict_do_nothing()
    )

    bind.execute(
        sa.text(
            "UPDATE users SET experience_points = 10 "
            "WHERE id = :user_id AND experience_points = 0"
        ),
        {"user_id": account_ids["user"]},
    )
    experience_logs = sa.table(
        "user_experience_logs",
        sa.column("user_id", sa.Integer),
        sa.column("source_type", sa.String),
        sa.column("source_id", sa.Integer),
        sa.column("delta", sa.Integer),
        sa.column("reason", sa.Text),
    )
    existing_xp_log = bind.execute(
        sa.text(
            "SELECT id FROM user_experience_logs "
            "WHERE user_id = :user_id AND source_type = 'demo_seed'"
        ),
        {"user_id": account_ids["user"]},
    ).scalar_one_or_none()
    if existing_xp_log is None:
        bind.execute(
            sa.insert(experience_logs).values(
                user_id=account_ids["user"],
                source_type="demo_seed",
                source_id=None,
                delta=10,
                reason="Demo seed data",
            )
        )

    submissions = sa.table(
        "event_submissions",
        sa.column("user_id", sa.Integer),
        sa.column("title", sa.String),
        sa.column("description", sa.Text),
        sa.column("starts_at", sa.DateTime(timezone=True)),
        sa.column("city", sa.String),
        sa.column("venue_name", sa.String),
        sa.column("venue_address", sa.String),
        sa.column("latitude", sa.Float),
        sa.column("longitude", sa.Float),
        sa.column("website_url", sa.Text),
        sa.column("organizer_name", sa.String),
        sa.column("artist_name", sa.String),
        sa.column("source_type", sa.String),
        sa.column("status", sa.String),
    )
    existing_submission = bind.execute(
        sa.text(
            "SELECT id FROM event_submissions "
            "WHERE title = 'Demo Submitted Event' AND user_id = :user_id"
        ),
        {"user_id": account_ids["user"]},
    ).scalar_one_or_none()
    if existing_submission is None:
        bind.execute(
            sa.insert(submissions).values(
                user_id=account_ids["user"],
                title="Demo Submitted Event",
                description="Demonstration event waiting for moderation.",
                starts_at=now + timedelta(days=60),
                city="Минск",
                venue_name="Demo Hall",
                venue_address="Demo Street, 1",
                latitude=53.9000,
                longitude=27.5600,
                website_url="https://example.com/events/demo-submission",
                organizer_name="ConcertMap Demo",
                artist_name="Demo Artist",
                source_type="site",
                status="pending",
            )
        )

    sync_runs = sa.table(
        "sync_runs",
        sa.column("city", sa.String),
        sa.column("page_size", sa.Integer),
        sa.column("status", sa.String),
        sa.column("received", sa.Integer),
        sa.column("synced", sa.Integer),
        sa.column("inserted", sa.Integer),
        sa.column("finished_at", sa.DateTime(timezone=True)),
    )
    existing_sync = bind.execute(
        sa.text(
            "SELECT id FROM sync_runs "
            "WHERE city = 'Минск' AND page_size = 20 AND status = 'succeeded'"
        )
    ).scalar_one_or_none()
    if existing_sync is None:
        bind.execute(
            sa.insert(sync_runs).values(
                city="Минск",
                page_size=20,
                status="succeeded",
                received=2,
                synced=2,
                inserted=2,
                finished_at=now,
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "DELETE FROM applications WHERE event_id IN "
            "(SELECT id FROM events WHERE kudago_id IN (990001, 990002))"
        )
    )
    bind.execute(
        sa.text(
            "DELETE FROM event_admin_events WHERE event_id IN "
            "(SELECT id FROM events WHERE kudago_id IN (990001, 990002))"
        )
    )
    bind.execute(sa.text("DELETE FROM groups WHERE telegram_invite_url LIKE 'https://t.me/demo-%-group'"))
    bind.execute(sa.text("DELETE FROM event_submissions WHERE title = 'Demo Submitted Event'"))
    bind.execute(sa.text("DELETE FROM sync_runs WHERE city = 'Минск' AND page_size = 20 AND status = 'succeeded'"))
    bind.execute(sa.text("DELETE FROM events WHERE kudago_id IN (990001, 990002)"))
    bind.execute(
        sa.text(
            "DELETE FROM user_roles WHERE user_id IN "
            "(SELECT id FROM users WHERE email IN "
            "('admin@example.com', 'user@example.com', 'event-admin@example.com'))"
        )
    )
    bind.execute(
        sa.text(
            "DELETE FROM users WHERE email IN "
            "('admin@example.com', 'user@example.com', 'event-admin@example.com')"
        )
    )
