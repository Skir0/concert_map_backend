import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from itsdangerous import BadSignature, SignatureExpired
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_current_user, get_optional_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.services.auth import COOKIE_NAME, authenticate_user, create_access_token, register_user
from app.services.email_verification import send_verification_email, serializer
from app.services.login_limiter import login_limiter


router = APIRouter(prefix="/api/auth", tags=["Auth"])
logger = logging.getLogger("app.auth")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    user = await register_user(db, data)
    if user is None:
        # Re-registration checks the password, so it shares the sign-in limit.
        login_limiter.check(data.email)
        user = await authenticate_user(db, data.email, data.password)
        if user is None:
            login_limiter.record_failure(data.email)
        if user is None or user.virify:
            raise HTTPException(status_code=409, detail="Email already registered")
    background_tasks.add_task(send_verification_email, user)
    return user


@router.get("/verify-email")
async def verify_email(token: str, db: AsyncSession = Depends(get_db)):
    try:
        user_id = serializer.loads(token, max_age=3600)
    except SignatureExpired:
        raise HTTPException(status_code=400, detail="Link expired. Register again.") from None
    except BadSignature:
        raise HTTPException(status_code=400, detail="Invalid verification token") from None

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="User not found. Register again.")
    if user.virify:
        raise HTTPException(status_code=409, detail="Email already confirmed")
    user.virify = True
    await db.commit()
    return {"message": "Email подтверждён. Теперь можно войти."}


@router.post("/login", response_model=UserResponse)
async def login(data: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    login_limiter.check(data.email)
    user = await authenticate_user(db, data.email, data.password)
    if user is None:
        login_limiter.record_failure(data.email)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    login_limiter.record_success(data.email)
    if not user.virify:
        raise HTTPException(status_code=403, detail="Confirm your email first")
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_access_token(user.id, user.auth_version),
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return user


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    # Revoke every token issued to the user, not only this browser's cookie:
    # a copied token stops working after sign-out (OWASP A07, API2).
    if user is not None:
        user.auth_version += 1
        await db.commit()
        logger.info("User %s signed out; issued tokens revoked", user.id)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )
    return response
