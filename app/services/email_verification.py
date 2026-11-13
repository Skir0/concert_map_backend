import asyncio

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from itsdangerous import URLSafeTimedSerializer

from app.core.config import settings
from app.models.user import User


serializer = URLSafeTimedSerializer(
    settings.jwt_secret_key.get_secret_value(), salt="email-verification-v2"
)


async def send_email(recipient: str, subject: str, body: str) -> None:
    mail = FastMail(ConnectionConfig(
        MAIL_USERNAME=settings.mail_username,
        MAIL_PASSWORD=settings.mail_password.get_secret_value(),
        MAIL_FROM=settings.mail_username,
        MAIL_SERVER="smtp.gmail.com",
        MAIL_PORT=465,
        MAIL_STARTTLS=False,
        MAIL_SSL_TLS=True,
    ))
    await asyncio.wait_for(
        mail.send_message(MessageSchema(
            subject=subject,
            recipients=[recipient],
            body=body,
            subtype=MessageType.plain,
        )),
        timeout=15,
    )


async def send_verification_email(user: User) -> None:
    token = serializer.dumps(user.id)
    url = f"{settings.base_url.rstrip('/')}/api/auth/verify-email?token={token}"
    await send_email(user.email, "Подтверждение регистрации",
                     f"Для завершения регистрации откройте ссылку: {url}\nСсылка действует 1 час.")
