from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import require_any_role, user_can_manage_event
from app.db.database import get_db
from app.models.user import User
from app.schemas.admin import EventAdminCreate, EventAdminUpdate
from app.schemas.db_event import EventResponse
from app.schemas.news import NewsCreate, NewsResponse, NewsUpdate
from app.services.event_admin import EventAdminService
from app.services.news import NewsService


router = APIRouter(prefix="/api/event-admin", tags=["Event Admin"])


@router.get("/events", response_model=list[EventResponse])
async def list_managed_events(
    created_by_current: bool = Query(default=False),
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    service = EventAdminService(db)
    return await service.list_managed_events(user.id, created_by_current=created_by_current)


@router.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_managed_event(
    data: EventAdminCreate,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    service = EventAdminService(db)
    try:
        return await service.create_event(user, **data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/events/{event_id}", response_model=EventResponse)
async def update_managed_event(
    event_id: int,
    data: EventAdminUpdate,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    service = EventAdminService(db)
    return await service.update_event(user, event_id, **data.model_dump(exclude_unset=True))


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_managed_event(
    event_id: int,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    service = EventAdminService(db)
    await service.delete_event(user, event_id)
    return None


@router.post(
    "/events/{event_id}/news",
    response_model=NewsResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_event_news(
    event_id: int,
    data: NewsCreate,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    if data.is_global:
        raise HTTPException(status_code=422, detail="Event news cannot set is_global=true")
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    try:
        return await NewsService(db).create_for_event(
            user,
            event_id,
            title=data.title,
            url=data.url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/events/{event_id}/news/{news_id}", response_model=NewsResponse)
async def update_event_news(
    event_id: int,
    news_id: int,
    data: NewsUpdate,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    try:
        return await NewsService(db).update_for_event(
            user,
            event_id,
            news_id,
            **data.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete(
    "/events/{event_id}/news/{news_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_event_news(
    event_id: int,
    news_id: int,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    try:
        await NewsService(db).delete_for_event(user, event_id, news_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return None


@router.get("/events/{event_id}/news", response_model=list[NewsResponse])
async def list_event_news_for_admin(
    event_id: int,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    try:
        return await NewsService(db).list_for_event(user, event_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/events/{event_id}/news/{news_id}", response_model=NewsResponse)
async def get_event_news_for_admin(
    event_id: int,
    news_id: int,
    user: User = Depends(require_any_role("admin", "event-admin")),
    db=Depends(get_db),
):
    try:
        return await NewsService(db).get_for_event(user, event_id, news_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

