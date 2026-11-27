from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.telegram_moderation import _authorize_telegram_admin
from app.api.users import count_users
from app.core.config import settings
from app.models.event import Event
from app.models.event_submission import EventSubmission, SubmissionStatus
from app.models.user import User
from app.models.user_experience_log import UserExperienceLog
from app.services.event_submission import (
    EventSubmissionService,
    MAX_SUBMISSIONS_PER_DAY,
    XP_FOR_APPROVED_EVENT,
)
from app.schemas.event_submission import EventSubmissionCreate


def test_event_submission_requires_complete_coordinates():
    payload = {
        "title": "Test show",
        "starts_at": datetime.now(timezone.utc) + timedelta(days=2),
        "venue_name": "Hall",
        "latitude": 53.9,
        "website_url": "https://example.com",
    }

    with pytest.raises(Exception):
        EventSubmissionCreate.model_validate(payload)


@pytest.mark.asyncio
async def test_create_submission_geocodes_venue_when_coordinates_missing(
    db_session: AsyncSession,
    monkeypatch,
):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    db_session.add(user)
    await db_session.commit()

    search = AsyncMock(return_value=[{
        "name": "Arena",
        "display_name": "Arena, Minsk",
        "latitude": 53.902,
        "longitude": 27.561,
    }])
    monkeypatch.setattr("app.services.event_submission.GeocodingService.search", search)

    payload = {
        "title": "Geocoded show",
        "starts_at": datetime.now(timezone.utc) + timedelta(days=2),
        "city": "Minsk",
        "venue_name": "Arena",
        "venue_address": "1 Pobediteley Avenue",
        "website_url": "https://example.com/geocoded",
    }

    submission = await EventSubmissionService(db_session).create_submission(user.id, payload)

    assert submission.latitude == 53.902
    assert submission.longitude == 27.561
    search.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_submission_rejects_invalid_payload(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    db_session.add(user)
    await db_session.commit()

    payload = {
        "title": "Test show",
        "starts_at": datetime.now(timezone.utc) + timedelta(days=2),
        "venue_name": "Hall",
        "website_url": "not-a-url",
    }

    service = EventSubmissionService(db_session)
    with pytest.raises(Exception):
        await service.create_submission(user.id, payload)


@pytest.mark.asyncio
async def test_create_submission_checks_daily_limit(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    db_session.add(user)
    for i in range(MAX_SUBMISSIONS_PER_DAY):
        db_session.add(
            EventSubmission(
                user_id=user.id,
                title=f"Event {i}",
                starts_at=datetime.now(timezone.utc) + timedelta(days=i + 1),
                venue_name="Venue",
                website_url="https://example.com",
                status=SubmissionStatus.PENDING,
            )
        )
    await db_session.commit()

    service = EventSubmissionService(db_session)
    payload = {
        "title": "Sixth event",
        "starts_at": datetime.now(timezone.utc) + timedelta(days=30),
        "venue_name": "Another venue",
        "website_url": "https://example.com/again",
    }

    with pytest.raises(Exception):
        await service.create_submission(user.id, payload)


@pytest.mark.asyncio
async def test_create_submission_rejects_duplicate_existing_event(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    db_session.add(user)
    db_session.add(
        Event(
            id=99,
            timepad_id=999,
            title="Existing Concert",
            starts_at=datetime.now(timezone.utc) + timedelta(days=5),
            place_name="Arena",
            city="Minsk",
            event_url="https://example.com/existing",
        )
    )
    await db_session.commit()

    service = EventSubmissionService(db_session)
    payload = {
        "title": "Existing Concert",
        "starts_at": datetime.now(timezone.utc) + timedelta(days=5),
        "city": "Minsk",
        "venue_name": "Arena",
        "website_url": "https://example.com/existing",
    }

    with pytest.raises(Exception):
        await service.create_submission(user.id, payload)


@pytest.mark.asyncio
async def test_approve_submission_adds_event_and_xp(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash", experience_points=0)
    admin = User(id=2, name="Admin", email="admin@example.com", password_hash="hash")
    submission = EventSubmission(
        id=1,
        user_id=user.id,
        title="Approved concert",
        starts_at=datetime.now(timezone.utc) + timedelta(days=10),
        venue_name="Club",
        website_url="https://example.com/approved",
        status=SubmissionStatus.PENDING,
    )
    db_session.add_all([user, admin, submission])
    await db_session.commit()

    service = EventSubmissionService(db_session)
    await service.approve_submission(admin, submission.id)

    stored_submission = await db_session.get(EventSubmission, submission.id)
    assert stored_submission.status == SubmissionStatus.APPROVED
    assert user.experience_points == XP_FOR_APPROVED_EVENT

    logs = await db_session.execute(
        select(UserExperienceLog).where(UserExperienceLog.user_id == user.id)
    )
    assert logs.scalars().first() is not None

    existing_event = await db_session.execute(
        select(Event).where(Event.title == "Approved concert")
    )
    event = existing_event.scalar_one_or_none()
    assert event is not None
    assert event.timepad_id == -submission.id


@pytest.mark.asyncio
async def test_reject_submission_keeps_event_out_of_db(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    admin = User(id=2, name="Admin", email="admin@example.com", password_hash="hash")
    submission = EventSubmission(
        id=1,
        user_id=user.id,
        title="Rejected concert",
        starts_at=datetime.now(timezone.utc) + timedelta(days=11),
        venue_name="Hall",
        website_url="https://example.com/rejected",
        status=SubmissionStatus.PENDING,
    )
    db_session.add_all([user, admin, submission])
    await db_session.commit()

    service = EventSubmissionService(db_session)
    await service.reject_submission(admin, submission.id, "Bad data")

    stored_submission = await db_session.get(EventSubmission, submission.id)
    assert stored_submission.status == SubmissionStatus.REJECTED
    assert stored_submission.rejection_reason == "Bad data"

    existing_event = await db_session.execute(
        select(Event).where(Event.title == "Rejected concert")
    )
    assert existing_event.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_telegram_admin_approval_records_telegram_identity(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    submission = EventSubmission(
        id=1,
        user_id=user.id,
        title="Telegram-approved concert",
        starts_at=datetime.now(timezone.utc) + timedelta(days=12),
        venue_name="Hall",
        website_url="https://example.com/telegram-approved",
        status=SubmissionStatus.PENDING,
    )
    second_submission = EventSubmission(
        id=2,
        user_id=user.id,
        title="Second Telegram-approved concert",
        starts_at=datetime.now(timezone.utc) + timedelta(days=13),
        venue_name="Another Hall",
        website_url="https://example.com/second-telegram-approved",
        status=SubmissionStatus.PENDING,
    )
    db_session.add_all([user, submission, second_submission])
    await db_session.commit()

    service = EventSubmissionService(db_session)
    reviewed = await service.approve_submission(
        None, submission.id, telegram_admin_id=9876543210
    )
    second_reviewed = await service.approve_submission(
        None, second_submission.id, telegram_admin_id=9876543210
    )

    assert reviewed.status == SubmissionStatus.APPROVED
    assert reviewed.reviewed_by_admin_id is None
    assert reviewed.reviewed_by_telegram_id == 9876543210
    assert second_reviewed.status == SubmissionStatus.APPROVED
    events = (await db_session.execute(select(Event))).scalars().all()
    assert {event.timepad_id for event in events} == {-1, -2}


@pytest.mark.asyncio
async def test_registered_user_count_is_available_to_authenticated_profile(db_session: AsyncSession):
    user = User(id=1, name="User", email="user@example.com", password_hash="hash")
    db_session.add(user)
    await db_session.commit()

    assert await count_users(user, db_session) == {"count": 1}


def test_internal_telegram_api_checks_shared_token_and_allowlist(monkeypatch):
    monkeypatch.setattr(settings, "telegram_moderation_token", SecretStr("internal-secret"))
    monkeypatch.setattr(settings, "telegram_admin_ids", [42])

    _authorize_telegram_admin(42, "internal-secret")
    with pytest.raises(HTTPException) as error:
        _authorize_telegram_admin(43, "internal-secret")
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        _authorize_telegram_admin(42, "wrong-secret")
    assert error.value.status_code == 401
