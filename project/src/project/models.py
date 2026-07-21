"""SQLAlchemy ORM models defining database tables for Users and Contacts."""

from datetime import datetime, date
from sqlalchemy import String, Integer, Date, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.project.database import Base


class User(Base):
    """Represents an application user with authentication details and relations.

    Attributes:
        id (int): Primary key ID.
        email (str): Unique user email address.
        hashed_password (str): Bcrypt encrypted password hash.
        is_verified (bool): Indicates if email address is confirmed.
        refresh_token (str | None): Active JWT refresh token string.
        avatar_url (str | None): URL pointing to user's profile image.
        created_at (datetime): Account creation timestamp.
        contacts (list[Contact]): List of contacts owned by the user.
    """
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    refresh_token: Mapped[str | None] = mapped_column(String(500), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    contacts: Mapped[list["Contact"]] = relationship("Contact", back_populates="owner", cascade="all, delete-orphan")


class Contact(Base):
    """Represents a contact entry created by a user.

    Attributes:
        id (int): Primary key ID.
        first_name (str): Contact's first name.
        last_name (str): Contact's last name.
        email (str): Contact's email address.
        phone (str): Contact's phone number.
        birthday (date): Contact's birth date.
        additional_data (str | None): Additional notes or information.
        owner_id (int): Foreign key referencing the owning user's ID.
        owner (User): Relation back to the owning User model.
    """
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(50), nullable=False)
    birthday: Mapped[date] = mapped_column(Date, nullable=False)
    additional_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    owner: Mapped["User"] = relationship("User", back_populates="contacts")