from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.event_submission import EventSubmission, SubmissionStatus
from app.models.user import User
from app.models.user_experience_log import UserExperienceLog
from app.schemas.event_submission import EventSubmissionCreate
from app.services.geocoding import GeocodingService

logger = logging.getLogger(__name__)
MAX_SUBMISSIONS_PER_DAY = 5
XP_FOR_APPROVED_EVENT = 10


class EventSubmissionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_submission(self, user_id: int, payload: dict) -> EventSubmission:
        validated = EventSubmissionCreate.model_validate(payload)
        user = await self.db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")

        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)
        daily_count = await self.db.scalar(
            select(func.count(EventSubmission.id)).where(
                EventSubmission.user_id == user_id,
                EventSubmission.created_at >= today_start,
                EventSubmission.created_at < today_end,
            )
        )
        if (daily_count or 0) >= MAX_SUBMISSIONS_PER_DAY:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Вы превысили лимит заявок на сегодня (максимум 5)",
            )

        duplicate = await self._find_duplicate(validated.model_dump())
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Такое событие уже существует в базе данных",
            )

        latitude = validated.latitude
        longitude = validated.longitude
        if latitude is None and longitude is None:
            latitude, longitude = await self._geocode_venue(validated)

        submission = EventSubmission(
            user_id=user_id,
            title=validated.title.strip(),
            description=validated.description.strip() if validated.description else None,
            starts_at=validated.starts_at,
            ends_at=validated.ends_at,
            city=(validated.city or "").strip() or None,
            venue_name=validated.venue_name.strip(),
            venue_address=(validated.venue_address or "").strip() or None,
            latitude=latitude,
            longitude=longitude,
            website_url=(validated.website_url or "").strip() or None,
            image_url=(validated.image_url or "").strip() or None,
            organizer_name=(validated.organizer_name or "").strip() or None,
            artist_name=(validated.artist_name or "").strip() or None,
            source_type=validated.source_type,
            status=SubmissionStatus.PENDING,
        )
        self.db.add(submission)
        await self.db.commit()
        await self.db.refresh(submission)
        return submission

    async def list_for_user(self, user_id: int, status: str | None = None):
        query = select(EventSubmission).where(EventSubmission.user_id == user_id)
        if status:
            query = query.where(EventSubmission.status == SubmissionStatus(status.lower()))
        query = query.order_by(EventSubmission.created_at.desc())
        result = await self.db.execute(query)
        return result.scalars().all()

    async def list_for_admin(self, status: str | None = None):
        query = select(EventSubmission).order_by(EventSubmission.created_at.desc())
        if status:
            query = query.where(EventSubmission.status == SubmissionStatus(status.lower()))
        result = await self.db.execute(query)
        return result.scalars().all()

    async def get_submission(self, submission_id: int):
        return await self.db.get(EventSubmission, submission_id)

    async def approve_submission(
        self,
        admin_user: User | None,
        submission_id: int,
        telegram_admin_id: int | None = None,
    ) -> EventSubmission:
        self._validate_reviewer(admin_user, telegram_admin_id)
        submission = await self.db.get(EventSubmission, submission_id)
        if submission is None:
            raise HTTPException(status_code=404, detail="Submission not found")
        if submission.status != SubmissionStatus.PENDING:
            raise HTTPException(status_code=409, detail="Submission has already been reviewed")
        submitting_user = await self.db.get(User, submission.user_id)
        if submitting_user is None:
            raise HTTPException(status_code=404, detail="Submission author not found")

        duplicate_event = await self._find_duplicate({
            "title": submission.title,
            "starts_at": submission.starts_at,
            "city": submission.city,
            "venue_name": submission.venue_name,
        })
        if duplicate_event is not None:
            submission.status = SubmissionStatus.REJECTED
            submission.rejection_reason = "Дубликат существующего события"
            self._set_reviewer(submission, admin_user, telegram_admin_id)
            submission.reviewed_at = datetime.now(timezone.utc)
            await self.db.commit()
            raise HTTPException(status_code=409, detail="Такое событие уже существует в базе данных")

        event = Event(
            timepad_id=-submission.id,
            title=submission.title,
            starts_at=submission.starts_at,
            place_name=submission.venue_name,
            city=submission.city,
            artist_name=submission.artist_name,
            latitude=submission.latitude,
            longitude=submission.longitude,
            event_url=submission.website_url,
        )
        self.db.add(event)
        await self.db.flush()

        submission.status = SubmissionStatus.APPROVED
        self._set_reviewer(submission, admin_user, telegram_admin_id)
        submission.reviewed_at = datetime.now(timezone.utc)

        submitting_user.experience_points += XP_FOR_APPROVED_EVENT
        log = UserExperienceLog(
            user_id=submission.user_id,
            source_type="event_submission_approved",
            source_id=submission.id,
            delta=XP_FOR_APPROVED_EVENT,
            reason=f"Approved event submission: {submission.title}",
        )
        self.db.add(log)
        await self.db.commit()
        await self.db.refresh(submission)
        return submission

    async def reject_submission(
        self,
        admin_user: User | None,
        submission_id: int,
        rejection_reason: str,
        telegram_admin_id: int | None = None,
    ) -> EventSubmission:
        self._validate_reviewer(admin_user, telegram_admin_id)
        submission = await self.db.get(EventSubmission, submission_id)
        if submission is None:
            raise HTTPException(status_code=404, detail="Submission not found")
        if submission.status != SubmissionStatus.PENDING:
            raise HTTPException(status_code=409, detail="Submission has already been reviewed")
        submission.status = SubmissionStatus.REJECTED
        submission.rejection_reason = rejection_reason.strip()
        self._set_reviewer(submission, admin_user, telegram_admin_id)
        submission.reviewed_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(submission)
        return submission

    @staticmethod
    def _validate_reviewer(
        admin_user: User | None,
        telegram_admin_id: int | None,
    ) -> None:
        if (admin_user is None) == (telegram_admin_id is None):
            raise ValueError("Exactly one administrator identity is required")

    @staticmethod
    def _set_reviewer(
        submission: EventSubmission,
        admin_user: User | None,
        telegram_admin_id: int | None,
    ) -> None:
        submission.reviewed_by_admin_id = admin_user.id if admin_user else None
        submission.reviewed_by_telegram_id = telegram_admin_id

    async def _find_duplicate(self, payload: dict):
        title = (payload.get("title") or "").strip().lower()
        starts_at = payload.get("starts_at")
        venue_name = (payload.get("venue_name") or "").strip().lower()
        city = (payload.get("city") or "").strip().lower()
        if not title or not starts_at or not venue_name:
            return None

        date_start = starts_at.replace(hour=0, minute=0, second=0, microsecond=0)
        date_end = starts_at.replace(hour=23, minute=59, second=59, microsecond=999999)
        query = select(Event).where(
            func.lower(Event.title) == title,
            Event.starts_at >= date_start,
            Event.starts_at <= date_end,
            func.lower(Event.place_name) == venue_name,
        )
        if city:
            query = query.where(func.lower(Event.city) == city)
        result = await self.db.execute(query.limit(1))
        return result.scalar_one_or_none()

    async def _geocode_venue(self, validated: EventSubmissionCreate) -> tuple[float | None, float | None]:
        query_parts = [
            validated.venue_name,
            validated.venue_address,
            validated.city,
        ]
        query = ", ".join(part.strip() for part in query_parts if part and part.strip())
        try:
            results = await GeocodingService().search(query, limit=1)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Venue geocoding failed: %s", type(exc).__name__)
            return None, None
        if not results:
            return None, None
        return results[0]["latitude"], results[0]["longitude"]

    async def get_user_experience(self, user_id: int):
        user = await self.db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        logs = await self.db.execute(
            select(UserExperienceLog)
            .where(UserExperienceLog.user_id == user_id)
            .order_by(UserExperienceLog.created_at.desc())
        )
        return {
            "user_id": user.id,
            "experience_points": user.experience_points,
            "logs": logs.scalars().all(),
        }
