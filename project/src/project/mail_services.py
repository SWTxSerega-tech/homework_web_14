import os
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import EmailStr

conf = ConnectionConfig(
    MAIL_USERNAME=os.getenv("MAIL_USERNAME", "example@mail.com"),
    MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", "password"),
    MAIL_FROM=os.getenv("MAIL_FROM", "example@mail.com"),
    MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
    MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.example.com"),
    MAIL_STARTTLS=os.getenv("MAIL_STARTTLS", "True").lower() in ('true', '1', 't'),
    MAIL_SSL_TLS=os.getenv("MAIL_SSL_TLS", "False").lower() in ('true', '1', 't'),
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True
)

async def send_verification_email(email: EmailStr, token: str) -> None:
    message = MessageSchema(
        subject="Email Verification",
        recipients=[email],
        body=f"Verify email: http://localhost:8000/auth/verify/{token}",
        subtype=MessageType.plain
    )
    fm = FastMail(conf)
    await fm.send_message(message)

async def send_reset_password_email(email: EmailStr, token: str) -> None:
    message = MessageSchema(
        subject="Password Reset Request",
        recipients=[email],
        body=f"Reset password: http://localhost:8000/auth/reset-password-confirm/{token}",
        subtype=MessageType.plain
    )
    fm = FastMail(conf)
    await fm.send_message(message)