from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.event_submission import EventSubmission, SubmissionStatus
from app.models.user import User
from app.models.user_experience_log import UserExperienceLog
from app.services.event_submission import (
    EventSubmissionService,
    MAX_SUBMISSIONS_PER_DAY,
    XP_FOR_APPROVED_EVENT,
)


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
            kudago_id=999,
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
    assert existing_event.scalar_one_or_none() is not None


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
