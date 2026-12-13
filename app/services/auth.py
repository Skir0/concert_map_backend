from datetime import datetime, timedelta, timezone
import logging

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.models.user import User
from app.models.rbac import Role, user_roles
from app.schemas.auth import RegisterRequest


COOKIE_NAME = "users_access_token"
JWT_ALGORITHM = "HS256"
# Issuer of access tokens; the server accepts only tokens with this "iss" (OWASP A07).
JWT_ISSUER = "concertmap-backend"
# Demo accounts from the seed migration 1a2b3c4d5e6f. Their passwords used to be
# published in the repository, so outside test environments they never sign
# in, whatever is stored in the database (OWASP A07, SEC-01).
DEMO_ACCOUNT_EMAILS = frozenset(
    {"admin@example.com", "user@example.com", "event-admin@example.com"}
)
password_hasher = PasswordHash.recommended()
# Keep password verification work comparable for unknown and known emails.
DUMMY_PASSWORD_HASH = password_hasher.hash("not-a-user-password")
logger = logging.getLogger(__name__)


def create_access_token(user_id: int, auth_version: int = 0) -> str:
    logger.debug("Creating access token for user %s", user_id)
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iss": JWT_ISSUER,
            "auth_version": auth_version,
            "iat": now,
            "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )


async def register_user(db: AsyncSession, data: RegisterRequest) -> User | None:
    logger.debug("Registering user")
    password_hash = await run_in_threadpool(password_hasher.hash, data.password)
    user = await db.scalar(
        insert(User)
        .values(**data.model_dump(exclude={"password"}), password_hash=password_hash)
        .on_conflict_do_nothing(constraint="uq_users_email")
        .returning(User)
    )
    if user is not None:
        user_role = await db.scalar(select(Role).where(Role.name == "user"))
        if user_role is None:
            user_role = Role(name="user")
            db.add(user_role)
            await db.flush()
        await db.execute(
            insert(user_roles).values(user_id=user.id, role_id=user_role.id)
        )
    await db.commit()
    if user is None:
        logger.warning("Registration rejected: email already registered")
    else:
        logger.info("User %s registered", user.id)
        user = await db.scalar(
            select(User)
            .options(selectinload(User.roles))
            .where(User.id == user.id)
        )
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    logger.debug("Authenticating user")
    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.email == email)
    )
    stored_hash = user.password_hash if user and user.password_hash else DUMMY_PASSWORD_HASH
    valid = await run_in_threadpool(password_hasher.verify, password, stored_hash)
    if not valid or user is None or not user.password_hash:
        logger.warning("Authentication rejected: invalid credentials")
        return None
    if email.strip().lower() in DEMO_ACCOUNT_EMAILS and not settings.seed_test_users:
        # Same response as a wrong password: the password was already verified,
        # so the timing does not differ either.
        logger.warning("Authentication rejected: demo account %s outside test environment", user.id)
        return None
    logger.info("User %s authenticated", user.id)
    return user
