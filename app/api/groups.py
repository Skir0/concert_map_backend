from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_optional_user, user_is_admin
from app.db.database import get_db
from app.models.application import Application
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


async def _groups_with_invite_access(
    db: AsyncSession, user: User | None, group_ids: list[int],
) -> set[int]:
    """Groups whose Telegram invite link the user may see.

    The link lets anyone enter the Telegram chat, bypassing join_group and the
    group capacity, so it is shown only to members and administrators
    (OWASP A01/A06, API3).
    """
    if user is None or not group_ids:
        return set()
    if await user_is_admin(db, user.id):
        return set(group_ids)
    member_of = await db.scalars(
        select(Application.group_id).where(
            Application.user_id == user.id,
            Application.group_id.in_(group_ids),
        )
    )
    return set(member_of.all())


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
        raise HTTPException(status_code=404, detail="Event not found") from None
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
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    groups = await GroupService(db, TelegramGroupService()).list_groups(event_id)
    visible = await _groups_with_invite_access(db, user, [group.id for group in groups])
    result = []
    for group in groups:
        item = GroupResponse.model_validate(group)
        if group.id not in visible:
            item.telegram_invite_url = None
        result.append(item)
    return result


@router.get(
    "/{group_id}/telegram-info",
    response_model=TelegramGroupInfoResponse,
)
async def get_telegram_group_info(
    group_id: DatabaseId,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    telegram_group_service: TelegramGroupService = Depends(
        get_telegram_group_service
    ),
):
    try:
        info = TelegramGroupInfoResponse.model_validate(
            await telegram_group_service.get_group_info(group_id)
        )
        if group_id not in await _groups_with_invite_access(db, user, [group_id]):
            info = info.model_copy(update={"invite_url": None})
        return info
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
        raise HTTPException(status_code=404, detail="Group not found") from None
    except MembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"group": group, "application": application}
