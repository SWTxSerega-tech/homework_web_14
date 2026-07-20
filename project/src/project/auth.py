"""Module for authentication, password hashing, and JWT token management."""

import os
import pickle
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
import redis.asyncio as redis

from src.project.database import SECRET_KEY, ALGORITHM, get_db, REDIS_URL
import src.project.models as models

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


async def get_redis_client() -> AsyncGenerator[redis.Redis, None]:
    """Provides an asynchronous Redis client instance as a dependency generator.

    Yields:
        redis.Redis: An active Redis client connection.
    """
    client = redis.from_url(REDIS_URL)
    try:
        yield client
    finally:
        await client.close()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies whether a plain-text password matches its stored hash.

    Args:
        plain_password (str): The plain-text password to check.
        hashed_password (str): The hashed password from the database.

    Returns:
        bool: True if the password matches, False otherwise.
    """
    pwd_bytes = plain_password.encode('utf-8')[:72]
    return pwd_context.verify(pwd_bytes.decode('utf-8', errors='ignore'), hashed_password)


def get_password_hash(password: str) -> str:
    """Generates a bcrypt hash for the given plain-text password.

    Args:
        password (str): The plain-text password to hash.

    Returns:
        str: The generated password hash.
    """
    pwd_bytes = password.encode('utf-8')[:72]
    return pwd_context.hash(pwd_bytes.decode('utf-8', errors='ignore'))


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Creates a short-lived access JWT token for user authorization.

    Args:
        data (dict): The payload data to encode within the token.
        expires_delta (timedelta | None, optional): Custom expiration duration.
            Defaults to 15 minutes if not specified.

    Returns:
        str: The encoded JWT access token.
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire, "scope": "access_token"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Creates a long-lived refresh JWT token for extending session lifetime.

    Args:
        data (dict): The payload data to encode within the token.
        expires_delta (timedelta | None, optional): Custom expiration duration.
            Defaults to 7 days if not specified.

    Returns:
        str: The encoded JWT refresh token.
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(days=7)
    to_encode.update({"exp": expire, "scope": "refresh_token"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_email_token(data: dict) -> str:
    """Creates a JWT token for email verification or password reset operations.

    Args:
        data (dict): Payload containing user details (e.g., email address).

    Returns:
        str: The encoded JWT email token valid for 24 hours.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    redis_pool: redis.Redis = Depends(get_redis_client)
) -> models.User:
    """Retrieves the authenticated user instance based on the provided Bearer token.

    Attempts to fetch user data from the Redis cache first. If cache misses, queries
    the database and caches the user object for subsequent requests.

    Args:
        token (str): Bearer access JWT token passed in request headers.
        db (Session): SQLAlchemy database session.
        redis_pool (redis.Redis): Async Redis client for caching.

    Raises:
        HTTPException: HTTP 401 Unauthorized if token is invalid or user is not found.

    Returns:
        models.User: The authenticated User object.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        scope: str = payload.get("scope")
        if email is None or scope != "access_token":
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    try:
        cached_user = await redis_pool.get(f"user:{email}")
        if cached_user:
            return pickle.loads(cached_user)
    except Exception:
        pass

    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise credentials_exception

    try:
        await redis_pool.setex(f"user:{email}", 1800, pickle.dumps(user))
    except Exception:
        pass

    return user