from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.group import (
    CreateGroupRequest,
    DatabaseId,
    GroupResponse,
    GroupMembershipResponse,
    TelegramGroupInfoResponse,
)
from app.services.groups import EventNotFound, GroupNotFound, GroupService, MembershipConflict
from app.services.telegram_groups import (
    TelegramGroupService,
    TelegramGroupServiceError,
    TelegramGroupNotFound,
    TelegramGroupServiceNotConfigured,
)


router = APIRouter(prefix="/api/db/groups", tags=["DB Groups"])


def get_telegram_group_service() -> TelegramGroupService:
    return TelegramGroupService()


@router.post("/", response_model=GroupMembershipResponse, status_code=status.HTTP_201_CREATED)
async def create_group(
    data: CreateGroupRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    telegram_group_service: TelegramGroupService = Depends(get_telegram_group_service),
):
    try:
        group, application = await GroupService(
            db, telegram_group_service
        ).create_group(data, user.id)
    except EventNotFound:
        raise HTTPException(status_code=404, detail="Event not found")
    except MembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TelegramGroupServiceNotConfigured as exc:
        raise HTTPException(
            status_code=503,
            detail="Telegram group creation is not configured",
        ) from exc
    except TelegramGroupServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"group": group, "application": application}


@router.get("/", response_model=list[GroupResponse])
async def list_groups(
    event_id: DatabaseId = Query(),
    db: AsyncSession = Depends(get_db),
):
    return await GroupService(db, TelegramGroupService()).list_groups(event_id)


@router.get(
    "/{group_id}/telegram-info",
    response_model=TelegramGroupInfoResponse,
)
async def get_telegram_group_info(
    group_id: DatabaseId,
    telegram_group_service: TelegramGroupService = Depends(
        get_telegram_group_service
    ),
):
    try:
        return await telegram_group_service.get_group_info(group_id)
    except TelegramGroupNotFound as exc:
        raise HTTPException(status_code=404, detail="Group not found") from exc
    except TelegramGroupServiceNotConfigured as exc:
        raise HTTPException(
            status_code=503,
            detail="Telegram group service is not configured",
        ) from exc
    except TelegramGroupServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{group_id}/applications", response_model=GroupMembershipResponse, status_code=status.HTTP_201_CREATED)
async def join_group(
    group_id: DatabaseId,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        group, application = await GroupService(
            db, TelegramGroupService()
        ).join_group(group_id, user.id)
    except GroupNotFound:
        raise HTTPException(status_code=404, detail="Group not found")
    except MembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"group": group, "application": application}
