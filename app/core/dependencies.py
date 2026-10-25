import logging

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.services.auth import COOKIE_NAME, JWT_ALGORITHM


cookie_scheme = APIKeyCookie(name=COOKIE_NAME, auto_error=False)
logger = logging.getLogger(__name__)


async def get_current_user(
    token: str | None = Depends(cookie_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )
    if not token:
        logger.debug("Authentication cookie missing")
        raise unauthorized
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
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

    user = await db.get(User, user_id)
    if user is None or not user.email or not user.password_hash:
        logger.warning("Authentication cookie rejected: user unavailable")
        raise unauthorized
    return user
