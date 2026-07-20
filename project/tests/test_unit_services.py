"""Unit tests for authentication helper functions, email delivery, and generator dependencies."""

import pytest
from datetime import timedelta
from unittest.mock import patch, AsyncMock, MagicMock
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.project.mail_services import send_verification_email, send_reset_password_email
from src.project.auth import (
    verify_password,
    get_password_hash,
    create_access_token,
    create_refresh_token,
    get_current_user,
    get_redis_client,
)
from src.project.database import get_db, REDIS_URL
import src.project.models as models


@pytest.mark.anyio
@patch("src.project.mail_services.FastMail.send_message", new_callable=AsyncMock)
async def test_mail_services(mock_send):
    """Tests dispatching of verification and password reset emails."""
    await send_verification_email("user@test.com", "dummytoken")
    assert mock_send.called

    await send_reset_password_email("user@test.com", "dummytoken")
    assert mock_send.called


def test_password_and_tokens():
    """Tests password hashing/verification and token encoding logic."""
    raw_pass = "mysecretpassword"
    hashed = get_password_hash(raw_pass)
    assert verify_password(raw_pass, hashed)
    assert not verify_password("wrongpass", hashed)

    token_acc = create_access_token({"sub": "user@test.com"}, expires_delta=timedelta(minutes=5))
    assert isinstance(token_acc, str)

    token_ref = create_refresh_token({"sub": "user@test.com"}, expires_delta=timedelta(days=1))
    assert isinstance(token_ref, str)


@pytest.mark.anyio
async def test_get_current_user_and_redis():
    """Tests `get_current_user` resolution with database fallback and invalid token scopes."""
    mock_db = MagicMock(spec=Session)
    mock_redis = AsyncMock()

    mock_user = models.User(id=1, email="cached@test.com")
    
    token = create_access_token({"sub": "cached@test.com"})

    mock_redis.get.return_value = None
    mock_db.query.return_value.filter.return_value.first.return_value = mock_user

    user = await get_current_user(token=token, db=mock_db, redis_pool=mock_redis)
    assert user.email == "cached@test.com"

    bad_token = create_refresh_token({"sub": "cached@test.com"})
    with pytest.raises(HTTPException):
        await get_current_user(token=bad_token, db=mock_db, redis_pool=mock_redis)


@pytest.mark.anyio
@patch("redis.asyncio.from_url")
async def test_redis_client_generator(mock_redis_from_url):
    """Tests life cycle management for the async Redis connection generator."""
    mock_client = AsyncMock()
    mock_redis_from_url.return_value = mock_client
    
    gen = get_redis_client()
    client = await anext(gen)
    assert client == mock_client
    
    try:
        await anext(gen)
    except StopAsyncIteration:
        pass
    mock_client.close.assert_called_once()


def test_get_db_generator():
    """Tests database session yields and teardown behavior in `get_db` generator."""
    gen = get_db()
    db = next(gen)
    assert db is not None
    try:
        next(gen)
    except StopIteration:
        pass