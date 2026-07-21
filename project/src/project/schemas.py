"""Pydantic schemas for data validation and request/response serialization."""

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, ConfigDict


class UserBase(BaseModel):
    """Base schema containing shared user attributes.

    Attributes:
        email (EmailStr): Valid email address.
    """
    email: EmailStr


class UserCreate(UserBase):
    """Schema for user registration requests.

    Attributes:
        password (str): Plain text user password.
    """
    password: str


class UserResponse(UserBase):
    """Schema for returning user data in API responses.

    Attributes:
        id (int): User ID.
        is_verified (bool): Email verification flag.
        avatar_url (Optional[str]): Profile picture URL.
        created_at (datetime): Timestamp when created.
    """
    id: int
    is_verified: bool
    avatar_url: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    """Schema for returning authentication tokens.

    Attributes:
        access_token (str): JWT access token.
        refresh_token (str): JWT refresh token.
        token_type (str): Token authorization type (e.g. Bearer).
    """
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class ContactBase(BaseModel):
    """Base schema for contact attributes.

    Attributes:
        first_name (str): Contact first name.
        last_name (str): Contact last name.
        email (EmailStr): Contact email address.
        phone (str): Phone number.
        birthday (date): Date of birth.
        additional_data (Optional[str]): Optional notes.
    """
    first_name: str
    last_name: str
    email: EmailStr
    phone: str
    birthday: date
    additional_data: Optional[str] = None


class ContactCreate(ContactBase):
    """Schema for creating a new contact."""
    pass


class ContactUpdate(ContactBase):
    """Schema for updating an existing contact."""
    pass


class ContactResponse(ContactBase):
    """Schema for contact API responses.

    Attributes:
        id (int): Contact ID.
        owner_id (int): ID of the owner user.
    """
    id: int
    owner_id: int

    model_config = ConfigDict(from_attributes=True)