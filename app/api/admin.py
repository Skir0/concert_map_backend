from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_current_user, require_admin
from app.db.database import get_db
from app.models.application import Application
from app.models.group import Group
from app.models.rbac import AdminAuditLog
from app.models.rbac import Role
from app.models.user import User
from app.models.event_submission import EventSubmission
from app.schemas.admin import (
    AdminApplicationUpdate,
    AdminGroupDetail,
    AdminGroupUpdate,
    AdminUserDetail,
    AdminUserRolesResponse,
    AdminUserRolesUpdate,
)
from app.schemas.db_event import EventResponse
from app.schemas.event_submission import EventSubmissionAdminRead, EventSubmissionReviewAction
from app.schemas.group import ApplicationResponse, GroupResponse
from app.schemas.user import UserResponse
from app.schemas.news import AdminNewsCreate, AdminNewsUpdate, NewsResponse
from app.services.event_submission import EventSubmissionService
from app.services.news import NewsService
from app.api.notifications_ws import publish_global_news


router = APIRouter(
    prefix="/api/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/news", response_model=list[NewsResponse])
async def list_news(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    is_global: bool | None = Query(default=None),
    event_id: int | None = Query(default=None, gt=0),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await NewsService(db).list_all(
        limit=limit, offset=skip, is_global=is_global, event_id=event_id
    )


@router.post("/news", response_model=NewsResponse, status_code=201)
async def create_global_news(
    data: AdminNewsCreate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        news = await NewsService(db).create(
            admin,
            title=data.title,
            url=data.url,
            event_id=data.event_id,
            is_global=data.is_global,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if news.is_global:
        await publish_global_news(news)
    return news


@router.get("/news/{news_id}", response_model=NewsResponse)
async def get_news(
    news_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await NewsService(db).get(news_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/news/{news_id}", response_model=NewsResponse)
async def update_global_news(
    news_id: int,
    data: AdminNewsUpdate,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        service = NewsService(db)
        existing = await service.get(news_id)
        was_global = existing.is_global
        news = await service.update(news_id, **data.model_dump(exclude_unset=True))
        if news.is_global and not was_global:
            await publish_global_news(news)
        return news
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/news/{news_id}", status_code=204)
async def delete_global_news(
    news_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        service = NewsService(db)
        news = await service.get(news_id)
        if not news.is_global:
            raise HTTPException(status_code=400, detail="Only global news can be deleted here")
        await service.delete(news_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return None


@router.get("/event-submissions", response_model=list[EventSubmissionAdminRead])
async def list_event_submissions(
    status: str | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = EventSubmissionService(db)
    submissions = await service.list_for_admin(status)
    result = []
    for submission in submissions:
        user = await db.get(User, submission.user_id)
        result.append(
            EventSubmissionAdminRead(
                **submission.__dict__,
                user_email=user.email if user else None,
                user_name=user.name if user else None,
            )
        )
    return result


@router.get("/event-submissions/{submission_id}", response_model=EventSubmissionAdminRead)
async def get_event_submission_detail(
    submission_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    submission = await db.get(EventSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    user = await db.get(User, submission.user_id)
    return EventSubmissionAdminRead(
        **submission.__dict__,
        user_email=user.email if user else None,
        user_name=user.name if user else None,
    )


@router.patch("/event-submissions/{submission_id}/approve", response_model=EventSubmissionAdminRead)
async def approve_event_submission(
    submission_id: int,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = EventSubmissionService(db)
    submission = await service.approve_submission(admin, submission_id)
    user = await db.get(User, submission.user_id)
    return EventSubmissionAdminRead(
        **submission.__dict__,
        user_email=user.email if user else None,
        user_name=user.name if user else None,
    )


@router.patch("/event-submissions/{submission_id}/reject", response_model=EventSubmissionAdminRead)
async def reject_event_submission(
    submission_id: int,
    data: EventSubmissionReviewAction,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if data.action != "reject":
        raise HTTPException(status_code=400, detail="Only reject action is supported by this endpoint")
    service = EventSubmissionService(db)
    submission = await service.reject_submission(admin, submission_id, data.rejection_reason or "Rejected by admin")
    user = await db.get(User, submission.user_id)
    return EventSubmissionAdminRead(
        **submission.__dict__,
        user_email=user.email if user else None,
        user_name=user.name if user else None,
    )


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.scalars(
        select(User)
        .options(selectinload(User.roles))
        .order_by(User.id)
        .offset(skip)
        .limit(limit)
    )
    return result.all()


@router.get("/users/{user_id}", response_model=AdminUserDetail)
async def get_user_detail(
    user_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    applications = await db.scalars(
        select(Application)
        .options(selectinload(Application.event), selectinload(Application.group))
        .where(Application.user_id == user_id)
        .order_by(Application.event_id, Application.id)
    )
    rows = applications.all()
    events_by_id = {app.event.id: app.event for app in rows}
    groups_by_id = {app.group.id: app.group for app in rows if app.group is not None}
    return {
        "user": user,
        "events": [EventResponse.model_validate(event) for event in events_by_id.values()],
        "groups": [GroupResponse.model_validate(group) for group in groups_by_id.values()],
    }


@router.patch("/users/{user_id}/roles", response_model=AdminUserRolesResponse)
async def update_user_roles(
    user_id: int,
    data: AdminUserRolesUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.id == user_id)
        .with_for_update()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    role = await db.scalar(select(Role).where(Role.name == data.role))
    if role is None:
        raise HTTPException(status_code=404, detail=f"Role not found: {data.role}")

    before_roles = sorted(role.name for role in user.roles)
    user.roles = [role]
    db.add(AdminAuditLog(
        actor_user_id=admin.id,
        action="update",
        entity_type="user_roles",
        entity_id=user.id,
        before={"roles": before_roles},
        after={"role": role.name},
    ))
    await db.commit()
    return {"user_id": user.id, "role": role.name}


@router.get("/groups", response_model=list[AdminGroupDetail])
async def list_groups(
    event_id: int | None = Query(default=None, gt=0, le=2147483647),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Group).options(
        selectinload(Group.applications).selectinload(Application.user).selectinload(User.roles)
    ).order_by(Group.id).offset(skip).limit(limit)
    if event_id is not None:
        query = query.where(Group.event_id == event_id)
    groups = (await db.scalars(query)).unique().all()
    return [
        {"group": group, "members": [application.user for application in group.applications]}
        for group in groups
    ]


@router.get("/groups/{group_id}", response_model=AdminGroupDetail)
async def get_group_detail(
    group_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    group = await db.scalar(
        select(Group)
        .options(
            selectinload(Group.applications)
            .selectinload(Application.user)
            .selectinload(User.roles)
        )
        .where(Group.id == group_id)
    )
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    return {"group": group, "members": [app.user for app in group.applications]}


@router.patch("/groups/{group_id}", response_model=GroupResponse)
async def update_group(
    group_id: int,
    data: AdminGroupUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    group = await db.scalar(select(Group).where(Group.id == group_id).with_for_update())
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    changes = data.model_dump(exclude_unset=True)
    if "max_people_count" in changes and changes["max_people_count"] is not None:
        if changes["max_people_count"] < group.current_people_count:
            raise HTTPException(status_code=409, detail="Capacity cannot be below current membership")
    before = {field: getattr(group, field) for field in changes}
    for field, value in changes.items():
        setattr(group, field, value)
    db.add(AdminAuditLog(
        actor_user_id=admin.id,
        action="update",
        entity_type="group",
        entity_id=group.id,
        before=before,
        after=changes,
    ))
    await db.commit()
    await db.refresh(group)
    return group


@router.patch("/applications/{application_id}", response_model=ApplicationResponse)
async def update_application_group(
    application_id: int,
    data: AdminApplicationUpdate,
    admin: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    application = await db.scalar(
        select(Application).where(Application.id == application_id).with_for_update()
    )
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    requested_group_id = data.group_id
    if requested_group_id == application.group_id:
        return application

    group_ids = sorted({group_id for group_id in (application.group_id, requested_group_id) if group_id is not None})
    groups = (await db.scalars(
        select(Group).where(Group.id.in_(group_ids)).order_by(Group.id).with_for_update()
    )).all() if group_ids else []
    groups_by_id = {group.id: group for group in groups}
    old_group = groups_by_id.get(application.group_id)
    new_group = groups_by_id.get(requested_group_id)
    if application.group_id is not None and old_group is None:
        raise HTTPException(status_code=409, detail="Current group is missing")
    if requested_group_id is not None:
        if new_group is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if new_group.event_id != application.event_id:
            raise HTTPException(status_code=409, detail="Group belongs to a different event")
        if new_group.max_people_count is not None and new_group.current_people_count >= new_group.max_people_count:
            raise HTTPException(status_code=409, detail="Group is full")
    if old_group is not None:
        if old_group.current_people_count <= 0:
            raise HTTPException(status_code=409, detail="Group member count is inconsistent")
        old_group.current_people_count -= 1
    if new_group is not None:
        new_group.current_people_count += 1
    before = {"group_id": application.group_id}
    application.group_id = requested_group_id
    db.add(AdminAuditLog(
        actor_user_id=admin.id,
        action="update",
        entity_type="application",
        entity_id=application.id,
        before=before,
        after={"group_id": requested_group_id},
    ))
    await db.commit()
    await db.refresh(application)
    return application
