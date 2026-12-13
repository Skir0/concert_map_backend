import logging

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyCookie
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.models.rbac import Permission, Role, event_admin_events, role_permissions, user_roles
from app.services.auth import COOKIE_NAME, JWT_ALGORITHM, JWT_ISSUER


cookie_scheme = APIKeyCookie(name=COOKIE_NAME, auto_error=False)
logger = logging.getLogger(__name__)


async def get_current_user(
    token: str | None = Depends(cookie_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    return await get_user_from_token(token, db)


async def get_optional_user(
    token: str | None = Depends(cookie_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Current user for public endpoints: None for anonymous or invalid sessions."""
    if not token:
        return None
    try:
        return await get_user_from_token(token, db)
    except HTTPException:
        return None


async def get_user_from_token(token: str | None, db: AsyncSession) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    if not token:
        logger.debug("Authentication cookie missing")
        raise unauthorized
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["sub", "exp", "iss"]},
        )
        subject = payload["sub"]
        if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal():
            raise ValueError("Invalid user ID")
        user_id = int(subject)
        if not 0 < user_id <= 2147483647:
            raise ValueError("Invalid user ID")
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError) as exc:
        logger.warning("Authentication cookie rejected: invalid or expired token")
        raise unauthorized from exc

    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.id == user_id)
    )
    if user is None or not user.email or not user.password_hash:
        logger.warning("Authentication cookie rejected: user unavailable")
        raise unauthorized
    if not user.virify:
        logger.warning("Access denied: user_id=%s has not confirmed email", user.id)
        raise HTTPException(status_code=403, detail="Confirm your email first")
    version = payload.get("auth_version", 0)
    if type(version) is not int or version != user.auth_version:
        logger.warning("Authentication cookie rejected: revoked token for user_id=%s", user.id)
        raise unauthorized
    return user


async def _user_has_any_role(db: AsyncSession, user_id: int, role_names: tuple[str, ...]) -> bool:
    role_id = await db.scalar(
        select(Role.id)
        .join(user_roles, user_roles.c.role_id == Role.id)
        .where(user_roles.c.user_id == user_id, Role.name.in_(role_names))
        .limit(1)
    )
    return role_id is not None


async def user_is_admin(db: AsyncSession, user_id: int) -> bool:
    return await _user_has_any_role(db, user_id, ("admin",))


async def user_can_manage_event(user: User, event_id: int, db: AsyncSession) -> bool:
    if await _user_has_any_role(db, user.id, ("admin",)):
        return True

    assignment = await db.scalar(
        select(event_admin_events.c.user_id)
        .where(
            event_admin_events.c.user_id == user.id,
            event_admin_events.c.event_id == event_id,
        )
        .limit(1)
    )
    return assignment is not None

def require_permission(permission_code: str):
    async def dependency(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
        permission = await db.scalar(
            select(Permission.id)
            .join(role_permissions, role_permissions.c.permission_id == Permission.id)
            .join(Role, Role.id == role_permissions.c.role_id)
            .join(user_roles, user_roles.c.role_id == Role.id)
            .join(User, User.id == user_roles.c.user_id)
            .where(User.id == user.id, Permission.code == permission_code)
            .limit(1)
        )
        if permission is None:
            logger.warning(
                "Access denied: user_id=%s lacks permission %s", user.id, permission_code,
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return dependency


def require_any_role(*role_names: str):
    roles = tuple({name.strip() for name in role_names if name and name.strip()})
    if not roles:
        raise ValueError("At least one role must be provided")

    async def dependency(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
        if not await _user_has_any_role(db, user.id, roles):
            logger.warning(
                "Access denied: user_id=%s lacks role %s", user.id, "|".join(sorted(roles)),
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user

    return dependency

require_admin = require_any_role("admin")


