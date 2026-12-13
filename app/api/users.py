import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_current_user, require_admin, require_permission
from app.db.database import get_db
from app.models.application import Application
from app.models.event import Event
from app.models.event_submission import EventSubmission
from app.models.group import Group
from app.models.news import News
from app.models.user import User
from app.schemas.db_event import EventResponse
from app.schemas.event_submission import EventSubmissionCreate, EventSubmissionCreateResponse, EventSubmissionRead
from app.schemas.group import GroupResponse
from app.schemas.news import NewsResponse
from app.schemas.user import UserAgeUpdate, UserCityUpdate, UserNameUpdate, UserResponse
from app.services.event_submission import EventSubmissionService
from app.services.news import NewsService


router = APIRouter(prefix="/api/users", tags=["Users"])
logger = logging.getLogger(__name__)


async def _save_profile(user: User, db: AsyncSession) -> User:
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Email already exists") from exc
    await db.refresh(user)
    logger.info("User %s profile updated", user.id)
    return user


@router.get("", response_model=list[UserResponse])
async def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_permission("users:read")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(
        select(User).options(selectinload(User.roles)).order_by(User.id).offset(skip).limit(limit)
    )
    return result.all()


@router.get("/count")
async def count_users(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    count = await db.scalar(select(func.count(User.id)))
    return {"count": count or 0}


@router.get("/me/events", response_model=list[EventResponse])
async def list_my_events(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Концерты, на которые подписан текущий пользователь."""
    result = await db.scalars(
        select(Event)
        .where(Event.applications.any(and_(
            Application.user_id == user.id,
            Application.group_id.is_(None),
        )))
        .order_by(Event.starts_at, Event.id)
        .offset(skip)
        .limit(limit)
    )
    return result.all()


@router.get("/me/news", response_model=list[NewsResponse])
async def list_my_news(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    event_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Новости событий, на которые подписан текущий пользователь."""
    if event_id is not None:
        result = await db.scalars(
            select(News)
            .join(Event, Event.id == News.event_id)
            .where(
                Event.applications.any(and_(
                    Application.user_id == user.id,
                    Application.group_id.is_(None),
                )),
                Event.id == event_id,
                News.is_global.is_(False),
            )
            .order_by(Event.starts_at.desc(), Event.id.desc(), News.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.unique().all()
    return await NewsService(db).list_for_user(user.id, limit=limit, offset=skip)


@router.get("/me/groups", response_model=list[GroupResponse])
async def list_my_groups(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Группы, в которых состоит текущий пользователь."""
    result = await db.scalars(
        select(Group)
        .where(Group.applications.any(Application.user_id == user.id))
        .order_by(Group.id)
        .offset(skip)
        .limit(limit)
    )
    return result.all()


@router.patch("/me/name", response_model=UserResponse)
async def update_my_name(
    data: UserNameUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user.name = data.name
    return await _save_profile(user, db)


@router.patch("/me/age", response_model=UserResponse)
async def update_my_age(
    data: UserAgeUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user.age = data.age
    return await _save_profile(user, db)


@router.patch("/me/city", response_model=UserResponse)
async def update_my_city(
    data: UserCityUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user.city = data.city
    return await _save_profile(user, db)


@router.post(
    "/me/event-submissions",
    response_model=EventSubmissionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_event_submission(
    data: EventSubmissionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = EventSubmissionService(db)
    submission = await service.create_submission(user.id, data.model_dump())
    return {
        "message": "Заявка на добавление события отправлена на модерацию",
        "submission": EventSubmissionRead.model_validate(submission),
    }


@router.get("/me/event-submissions", response_model=list[EventSubmissionRead])
async def list_my_event_submissions(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = EventSubmissionService(db)
    return [EventSubmissionRead.model_validate(item) for item in await service.list_for_user(user.id, status)]


@router.get("/me/event-submissions/{submission_id}", response_model=EventSubmissionRead)
async def get_my_event_submission(
    submission_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    submission = await db.get(EventSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    if submission.user_id != user.id:
        logger.warning("Access denied: user_id=%s to event submission %s", user.id, submission_id)
        raise HTTPException(status_code=403, detail="Access denied")
    return submission


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    _: User = Depends(require_permission("users:read")),
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(
        select(User).options(selectinload(User.roles)).where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    await db.delete(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="User has related applications and cannot be deleted",
        ) from exc
    logger.info("User %s deleted", user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
