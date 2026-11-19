from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.account_changes import (
    ChangeConfirmation, EmailChangeRequest, PasswordChangeConfirmation, PasswordCheck,
)
from app.services import account_changes as changes
from app.services.auth import COOKIE_NAME, password_hasher


router = APIRouter(tags=["Account changes"])
PAGE = Path(__file__).resolve().parents[1] / "static" / "account.html"


@router.get("/account", include_in_schema=False)
@router.get("/account/change-email", include_in_schema=False)
@router.get("/account/change-password", include_in_schema=False)
async def account_page():
    return FileResponse(PAGE, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
                                   "style-src 'unsafe-inline'; connect-src 'self'; "
                                   "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    })


@router.get("/account/verify-email", include_in_schema=False)
async def verify_email_page():
    return FileResponse(
        Path(__file__).resolve().parents[1] / "static" / "verify-email.html",
        headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline'; "
                                       "style-src 'unsafe-inline'; connect-src 'self'; "
                                       "img-src 'self' data:; form-action 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'",
        },
    )


@router.post("/api/auth/change-email/request", status_code=202)
async def request_email_change(data: EmailChangeRequest, response: Response,
                               user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)):
    await changes.check_current_password(user, data.current_password)
    if data.new_email == user.email:
        raise HTTPException(400, "Укажите новый email.")
    if await db.scalar(select(User.id).where(User.email == data.new_email)) is not None:
        raise HTTPException(409, "Email уже занят.")
    await changes.send_change_email(user, "email", str(data.new_email))
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Письмо отправлено на новый email. Подтвердите изменение по ссылке."}


@router.post("/api/auth/change-password/request", status_code=202)
async def request_password_change(data: PasswordCheck, response: Response,
                                  user: User = Depends(get_current_user)):
    await changes.check_current_password(user, data.current_password)
    await changes.send_change_email(user, "password", user.email)
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Письмо для смены пароля отправлено на вашу почту."}


@router.post("/api/auth/change-email/confirm")
async def confirm_email_change(data: ChangeConfirmation, response: Response,
                               background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    user, claims = await changes.confirmation_user(db, data.token, "email")
    new_email = claims.get("new_email")
    if not isinstance(new_email, str) or not new_email or new_email == user.email:
        raise HTTPException(400, "Ссылка недействительна.")
    if await db.scalar(select(User.id).where(User.email == new_email)) is not None:
        raise HTTPException(409, "Email уже занят. Запросите смену на другой адрес.")
    old_email = user.email
    user.email = new_email
    user.virify = True
    user.auth_version += 1
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Email уже занят. Запросите смену на другой адрес.") from exc
    response.delete_cookie(COOKIE_NAME, path="/")
    response.headers["Cache-Control"] = "no-store"
    background.add_task(changes.notify_account_change, old_email, "email")
    return {"message": "Email изменён. Войдите с новым адресом и прежним паролем."}


@router.post("/api/auth/change-password/confirm")
async def confirm_password_change(data: PasswordChangeConfirmation, response: Response,
                                  background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    user, _ = await changes.confirmation_user(db, data.token, "password")
    if await run_in_threadpool(password_hasher.verify, data.new_password, user.password_hash):
        raise HTTPException(400, "Новый пароль должен отличаться от текущего.")
    user.password_hash = await run_in_threadpool(password_hasher.hash, data.new_password)
    user.auth_version += 1
    await db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    response.headers["Cache-Control"] = "no-store"
    background.add_task(changes.notify_account_change, user.email, "password")
    return {"message": "Пароль изменён. Все сессии завершены. Войдите с новым паролем."}
