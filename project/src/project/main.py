"""Main FastAPI application module defining API routes, rate limiting, and middleware."""

import os
import jwt
from typing import List
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi_limiter import FastHTMLimiter
from fastapi_limiter.depends import RateLimiter
import cloudinary
import cloudinary.uploader
from sqlalchemy.orm import Session

from src.project.database import get_db, Base, engine, SECRET_KEY, ALGORITHM
from src.project.schemas import UserCreate, UserResponse, Token, ContactCreate, ContactUpdate, ContactResponse
from src.project.models import User
import src.project.crud as crud
from src.project.auth import (
    get_current_user,
    verify_password,
    get_password_hash,
    create_access_token,
    create_refresh_token,
    create_email_token,
)
from src.project.mail_services import send_verification_email, send_reset_password_email

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Contacts Management API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_NAME", "demo"),
    api_key=os.getenv("CLOUDINARY_API_KEY", "123456789"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET", "secret"),
    secure=True
)


@app.post("/auth/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(user_data: UserCreate, db: Session = Depends(get_db)):
    """Registers a new user and dispatches a verification email.

    Args:
        user_data (UserCreate): Registration data (email and password).
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 409 Conflict if email is already registered.

    Returns:
        UserResponse: Created user representation.
    """
    existing_user = crud.get_user_by_email(db, user_data.email)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User already exists")

    new_user = crud.create_user(db, user_data)
    token = create_email_token({"sub": new_user.email})
    await send_verification_email(new_user.email, token)
    return new_user


@app.get("/auth/verify/{token}")
async def verify_email(token: str, db: Session = Depends(get_db)):
    """Verifies a user's email address using a token.

    Args:
        token (str): JWT email token.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 400 Bad Request if token is invalid or expired.

    Returns:
        dict: Success message.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")

    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User not found")

    crud.verify_user_email(db, user)
    return {"message": "Email verified successfully"}


@app.post("/auth/login", response_model=Token, status_code=status.HTTP_201_CREATED)
async def login(user_data: UserCreate, db: Session = Depends(get_db)):
    """Authenticates a user and issues access/refresh JWT tokens.

    Args:
        user_data (UserCreate): Login credentials.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 401 Unauthorized if credentials or verification fail.

    Returns:
        Token: Token pair.
    """
    user = crud.get_user_by_email(db, user_data.email)
    if not user or not verify_password(user_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email not verified")

    access_token = create_access_token({"sub": user.email})
    refresh_token = create_refresh_token({"sub": user.email})
    crud.update_user_refresh_token(db, user, refresh_token)

    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}


@app.post("/auth/refresh", response_model=Token)
async def refresh_tokens(payload: dict, db: Session = Depends(get_db)):
    """Refreshes access and refresh tokens using a valid refresh token.

    Args:
        payload (dict): Payload containing `refresh_token`.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 401 Unauthorized if token is invalid or unassigned.

    Returns:
        Token: Fresh JWT token pair.
    """
    refresh_token = payload.get("refresh_token")
    try:
        data = jwt.decode(refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        if data.get("scope") != "refresh_token":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid scope")
        email = data.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user = crud.get_user_by_email(db, email)
    if not user or user.refresh_token != refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    new_access = create_access_token({"sub": email})
    new_refresh = create_refresh_token({"sub": email})
    crud.update_user_refresh_token(db, user, new_refresh)

    return {"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"}


@app.patch("/users/avatar", response_model=UserResponse)
async def update_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Uploads and updates the user profile avatar via Cloudinary.

    Args:
        file (UploadFile): Avatar image file.
        current_user (User): Authenticated user dependency.
        db (Session): Database session.

    Returns:
        UserResponse: Updated user details including avatar URL.
    """
    res = cloudinary.uploader.upload(file.file, folder="avatars", public_id=f"user_{current_user.id}")
    avatar_url = res.get("secure_url")
    return crud.update_user_avatar(db, current_user, avatar_url)


@app.post("/auth/request-password-reset")
async def request_password_reset(payload: dict, db: Session = Depends(get_db)):
    """Requests a password reset email for a given user email.

    Args:
        payload (dict): Payload containing target `email`.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 404 Not Found if email is not registered.

    Returns:
        dict: Success status message.
    """
    email = payload.get("email")
    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    token = create_email_token({"sub": email})
    await send_reset_password_email(email, token)
    return {"message": "Password reset email sent"}


@app.get("/auth/reset-password-confirm/{token}")
async def confirm_reset_password_token(token: str):
    """Validates password reset token before resetting.

    Args:
        token (str): Password reset token.

    Raises:
        HTTPException: HTTP 400 Bad Request if invalid.

    Returns:
        dict: Confirmation response.
    """
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return {"message": "Token valid"}
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")


@app.post("/auth/reset-password")
async def reset_password(payload: dict, db: Session = Depends(get_db)):
    """Resets user password using reset token and new password.

    Args:
        payload (dict): Payload containing `token` and `new_password`.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 400 Bad Request or HTTP 404 Not Found.

    Returns:
        dict: Success message.
    """
    token = payload.get("token")
    new_password = payload.get("new_password")
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = data.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")

    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    crud.reset_user_password(db, user, get_password_hash(new_password))
    return {"message": "Password reset successfully"}


@app.post("/contacts", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
async def create_contact(
    contact: ContactCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Creates a new contact record for the authenticated user.

    Args:
        contact (ContactCreate): Contact schema.
        current_user (User): Current user.
        db (Session): Database session.

    Returns:
        ContactResponse: Created contact data.
    """
    return crud.create_contact(db, contact, current_user.id)


@app.get("/contacts", response_model=List[ContactResponse])
async def get_contacts(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves paginated contacts owned by current user.

    Args:
        skip (int): Offset.
        limit (int): Max contacts limit.
        current_user (User): Current user.
        db (Session): Database session.

    Returns:
        List[ContactResponse]: Contacts list.
    """
    return crud.get_contacts(db, current_user.id, skip, limit)


@app.get("/contacts/search", response_model=List[ContactResponse])
async def search_contacts(
    query: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Searches user contacts by first name, last name, or email.

    Args:
        query (str): Query string.
        current_user (User): Current user.
        db (Session): Database session.

    Returns:
        List[ContactResponse]: Search results.
    """
    return crud.search_contacts(db, query, current_user.id)


@app.get("/contacts/birthdays", response_model=List[ContactResponse])
async def upcoming_birthdays(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetches contacts with birthdays in the upcoming 7 days.

    Args:
        current_user (User): Current user.
        db (Session): Database session.

    Returns:
        List[ContactResponse]: Contacts list.
    """
    return crud.get_upcoming_birthdays(db, current_user.id)


@app.get("/contacts/{contact_id}", response_model=ContactResponse)
async def get_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetches a specific contact by ID.

    Args:
        contact_id (int): Target contact ID.
        current_user (User): Current user.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 404 Not Found if contact missing.

    Returns:
        ContactResponse: Contact object.
    """
    contact = crud.get_contact_by_id(db, contact_id, current_user.id)
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    return contact


@app.put("/contacts/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: int,
    contact_data: ContactUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Updates contact details for given contact ID.

    Args:
        contact_id (int): Target contact ID.
        contact_data (ContactUpdate): Updated fields.
        current_user (User): Current user.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 404 Not Found if contact missing.

    Returns:
        ContactResponse: Updated contact object.
    """
    contact = crud.update_contact(db, contact_id, contact_data, current_user.id)
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    return contact


@app.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Deletes a contact record by ID.

    Args:
        contact_id (int): Target contact ID.
        current_user (User): Current user.
        db (Session): Database session.

    Raises:
        HTTPException: HTTP 404 Not Found if contact missing.
    """
    contact = crud.delete_contact(db, contact_id, current_user.id)
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")