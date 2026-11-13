import hmac
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.schemas.event_submission import EventSubmissionAdminRead, EventSubmissionRead
from app.services.event_submission import EventSubmissionService


router = APIRouter(prefix="/api/internal/telegram", tags=["Telegram Moderation"])


class TelegramSubmissionReview(BaseModel):
    telegram_user_id: int = Field(gt=0)
    action: Literal["approve", "reject"]
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def validate_rejection_reason(self):
        if self.action == "reject" and not (
            self.rejection_reason and self.rejection_reason.strip()
        ):
            raise ValueError("rejection_reason is required when rejecting")
        return self


def _authorize_telegram_admin(telegram_user_id: int, token: str) -> None:
    expected_token = (
        settings.telegram_moderation_token.get_secret_value()
        if settings.telegram_moderation_token
        else ""
    )
    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram moderation is not configured",
        )
    if not hmac.compare_digest(token.encode("utf-8"), expected_token.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal token",
        )
    if telegram_user_id not in settings.telegram_admin_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Telegram administrator is not allowed",
        )


async def _admin_read(db: AsyncSession, submission) -> EventSubmissionAdminRead:
    user = await db.get(User, submission.user_id)
    return EventSubmissionAdminRead(
        **submission.__dict__,
        user_email=user.email if user else None,
        user_name=user.name if user else None,
    )


@router.get("/event-submissions", response_model=list[EventSubmissionAdminRead])
async def list_pending_submissions(
    telegram_user_id: int = Query(gt=0),
    token: str = Header(alias="X-Telegram-Moderation-Token"),
    db: AsyncSession = Depends(get_db),
):
    _authorize_telegram_admin(telegram_user_id, token)
    submissions = await EventSubmissionService(db).list_for_admin("pending")
    return [await _admin_read(db, item) for item in submissions]


@router.post(
    "/event-submissions/{submission_id}/review",
    response_model=EventSubmissionRead,
)
async def review_submission(
    submission_id: int,
    data: TelegramSubmissionReview,
    token: str = Header(alias="X-Telegram-Moderation-Token"),
    db: AsyncSession = Depends(get_db),
):
    _authorize_telegram_admin(data.telegram_user_id, token)
    service = EventSubmissionService(db)
    if data.action == "approve":
        submission = await service.approve_submission(
            None,
            submission_id,
            telegram_admin_id=data.telegram_user_id,
        )
    else:
        submission = await service.reject_submission(
            None,
            submission_id,
            data.rejection_reason or "",
            telegram_admin_id=data.telegram_user_id,
        )
    return submission
