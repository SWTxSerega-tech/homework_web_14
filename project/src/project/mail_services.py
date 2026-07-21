"""Module for constructing and delivering transactional emails using FastMail."""

import os
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig, MessageType
from pydantic import EmailStr

conf = ConnectionConfig(
    MAIL_USERNAME=os.getenv("MAIL_USERNAME", "example@meta.ua"),
    MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", "secretpassword"),
    MAIL_FROM=os.getenv("MAIL_FROM", "example@meta.ua"),
    MAIL_PORT=int(os.getenv("MAIL_PORT", 465)),
    MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.meta.ua"),
    MAIL_STARTTLS=False,
    MAIL_SSL_TLS=True,
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True
)


async def send_verification_email(email: EmailStr, token: str) -> None:
    """Sends an account verification email containing a JWT verification token.

    Args:
        email (EmailStr): Recipient's email address.
        token (str): Encoded JWT email verification token.
    """
    message = MessageSchema(
        subject="Email Verification",
        recipients=[email],
        body=f"<p>Please verify your email by clicking <a href='http://localhost:8000/auth/verify/{token}'>here</a>.</p>",
        subtype=MessageType.html
    )
    fm = FastMail(conf)
    await fm.send_message(message)


async def send_reset_password_email(email: EmailStr, token: str) -> None:
    """Sends a password reset email containing a reset confirmation link.

    Args:
        email (EmailStr): Recipient's email address.
        token (str): Encoded JWT password reset token.
    """
    message = MessageSchema(
        subject="Password Reset Request",
        recipients=[email],
        body=f"<p>Reset your password by clicking <a href='http://localhost:8000/auth/reset-password-confirm/{token}'>here</a>.</p>",
        subtype=MessageType.html
    )
    fm = FastMail(conf)
    await fm.send_message(message)