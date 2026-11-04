from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import require_any_role, user_can_manage_event
from app.db.database import get_db
from app.models.user import User
from app.schemas.admin import EventAdminUpdate
from app.schemas.db_event import EventResponse
from app.services.event_admin import EventAdminService


router = APIRouter(prefix="/api/event-admin", tags=["Event Admin"])


@router.get("/events", response_model=list[EventResponse])
async def list_managed_events(
    user: User = Depends(require_any_role("event-admin", "admin")),
    db=Depends(get_db),
):
    service = EventAdminService(db)
    return await service.list_managed_events(user.id)


@router.patch("/events/{event_id}", response_model=EventResponse)
async def update_managed_event(
    event_id: int,
    data: EventAdminUpdate,
    user: User = Depends(require_any_role("event-admin", "admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    service = EventAdminService(db)
    return await service.update_event(user, event_id, **data.model_dump(exclude_unset=True))


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_managed_event(
    event_id: int,
    user: User = Depends(require_any_role("event-admin", "admin")),
    db=Depends(get_db),
):
    if not await user_can_manage_event(user, event_id, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this event")
    service = EventAdminService(db)
    await service.delete_event(user, event_id)
    return None

