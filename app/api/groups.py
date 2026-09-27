from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.schemas.group import (
    CreateGroupRequest,
    DatabaseId,
    GroupMembershipResponse,
    JoinGroupRequest,
)
from app.services.groups import EventNotFound, GroupNotFound, GroupService, MembershipConflict


router = APIRouter(prefix="/api/db/groups", tags=["DB Groups"])


@router.post("/", response_model=GroupMembershipResponse, status_code=status.HTTP_201_CREATED)
async def create_group(data: CreateGroupRequest, db: AsyncSession = Depends(get_db)):
    try:
        group, application = await GroupService(db).create_group(data)
    except EventNotFound:
        raise HTTPException(status_code=404, detail="Event not found")
    except MembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"group": group, "application": application}


@router.post("/{group_id}/applications", response_model=GroupMembershipResponse, status_code=status.HTTP_201_CREATED)
async def join_group(group_id: DatabaseId, data: JoinGroupRequest, db: AsyncSession = Depends(get_db)):
    try:
        group, application = await GroupService(db).join_group(group_id, data.user)
    except GroupNotFound:
        raise HTTPException(status_code=404, detail="Group not found")
    except MembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"group": group, "application": application}
