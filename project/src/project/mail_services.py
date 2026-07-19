import os
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import EmailStr

conf = ConnectionConfig(
    MAIL_USERNAME=os.environ["MAIL_USERNAME"],
    MAIL_PASSWORD=os.environ["MAIL_PASSWORD"],
    MAIL_FROM=os.environ["MAIL_FROM"],
    MAIL_PORT=int(os.environ["MAIL_PORT"]),
    MAIL_SERVER=os.environ["MAIL_SERVER"],
    MAIL_STARTTLS=os.environ["MAIL_STARTTLS"].lower() in ('true', '1', 't'),
    MAIL_SSL_TLS=os.environ["MAIL_SSL_TLS"].lower() in ('true', '1', 't'),
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True
)

async def send_verification_email(email: EmailStr, token: str):
    message = MessageSchema(
        subject="Email Verification",
        recipients=[email],
        body=f"Verify email: http://localhost:8000/auth/verify/{token}",
        subtype=MessageType.plain
    )
    fm = FastMail(conf)
    await fm.send_message(message)

async def send_reset_password_email(email: EmailStr, token: str):
    message = MessageSchema(
        subject="Password Reset Request",
        recipients=[email],
        body=f"Reset password: http://localhost:8000/auth/reset-password-confirm/{token}",
        subtype=MessageType.plain
    )
    fm = FastMail(conf)
    await fm.send_message(message)