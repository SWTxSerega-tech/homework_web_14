"""CRUD (Create, Read, Update, Delete) database operations for Users and Contacts."""

from datetime import date, timedelta
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, extract

from src.project.models import User, Contact
from src.project.schemas import UserCreate, ContactCreate, ContactUpdate


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Retrieve a single user by their email address.

    Args:
        db (Session): SQLAlchemy database session.
        email (str): Email address of the user to search for.

    Returns:
        Optional[User]: The User object if found, otherwise None.
    """
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, user: UserCreate) -> User:
    """Create a new user record in the database.

    Args:
        db (Session): SQLAlchemy database session.
        user (UserCreate): Schema containing initial user data (email, password).

    Returns:
        User: The created User instance.
    """
    from src.project.auth import get_password_hash

    hashed_password = get_password_hash(user.password)
    db_user = User(email=user.email, hashed_password=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def update_user_refresh_token(db: Session, user: User, refresh_token: Optional[str]) -> None:
    """Update or clear the refresh token for a specific user.

    Args:
        db (Session): SQLAlchemy database session.
        user (User): The target User model instance.
        refresh_token (Optional[str]): New JWT refresh token string or None to revoke.
    """
    user.refresh_token = refresh_token
    db.commit()


def verify_user_email(db: Session, user: User) -> None:
    """Mark user account as verified upon successful email token validation.

    Args:
        db (Session): SQLAlchemy database session.
        user (User): The target User instance to verify.
    """
    user.is_verified = True
    db.commit()


def update_user_avatar(db: Session, user: User, avatar_url: str) -> User:
    """Update user's avatar image URL.

    Args:
        db (Session): SQLAlchemy database session.
        user (User): The target User instance.
        avatar_url (str): Cloudinary or remote image URL.

    Returns:
        User: The updated User object.
    """
    user.avatar_url = avatar_url
    db.commit()
    db.refresh(user)
    return user


def reset_user_password(db: Session, user: User, new_hashed_password: str) -> None:
    """Set a new hashed password for the user.

    Args:
        db (Session): SQLAlchemy database session.
        user (User): Target User instance.
        new_hashed_password (str): Encrypted password hash string.
    """
    user.hashed_password = new_hashed_password
    db.commit()


def get_contacts(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[Contact]:
    """Fetch paginated contacts belonging to a specific user.

    Args:
        db (Session): Database session.
        user_id (int): ID of the owner user.
        skip (int, optional): Pagination offset. Defaults to 0.
        limit (int, optional): Maximum records to return. Defaults to 100.

    Returns:
        List[Contact]: List of Contact instances.
    """
    return db.query(Contact).filter(Contact.owner_id == user_id).offset(skip).limit(limit).all()


def get_contact_by_id(db: Session, contact_id: int, user_id: int) -> Optional[Contact]:
    """Retrieve a specific contact owned by a user by its ID.

    Args:
        db (Session): Database session.
        contact_id (int): ID of the contact.
        user_id (int): Owner's user ID.

    Returns:
        Optional[Contact]: Contact object if found and authorized, else None.
    """
    return db.query(Contact).filter(Contact.id == contact_id, Contact.owner_id == user_id).first()


def create_contact(db: Session, contact: ContactCreate, user_id: int) -> Contact:
    """Create a new contact associated with a user.

    Args:
        db (Session): Database session.
        contact (ContactCreate): Input contact data schema.
        user_id (int): Owner's user ID.

    Returns:
        Contact: The created Contact database model.
    """
    db_contact = Contact(**contact.model_dump(), owner_id=user_id)
    db.add(db_contact)
    db.commit()
    db.refresh(db_contact)
    return db_contact


def update_contact(
    db: Session, contact_id: int, contact: ContactUpdate, user_id: int
) -> Optional[Contact]:
    """Update contact attributes if it belongs to the given user.

    Args:
        db (Session): Database session.
        contact_id (int): ID of contact to update.
        contact (ContactUpdate): Updated fields schema.
        user_id (int): Owner's user ID.

    Returns:
        Optional[Contact]: Updated Contact instance, or None if not found.
    """
    db_contact = get_contact_by_id(db, contact_id, user_id)
    if not db_contact:
        return None

    for key, value in contact.model_dump().items():
        setattr(db_contact, key, value)

    db.commit()
    db.refresh(db_contact)
    return db_contact


def delete_contact(db: Session, contact_id: int, user_id: int) -> Optional[Contact]:
    """Delete a contact record owned by the user.

    Args:
        db (Session): Database session.
        contact_id (int): Target contact ID.
        user_id (int): Owner's user ID.

    Returns:
        Optional[Contact]: Deleted Contact record, or None if not found.
    """
    db_contact = get_contact_by_id(db, contact_id, user_id)
    if db_contact:
        db.delete(db_contact)
        db.commit()
    return db_contact


def search_contacts(db: Session, query: str, user_id: int) -> List[Contact]:
    """Search user contacts by matching first name, last name, or email.

    Args:
        db (Session): Database session.
        query (str): Search string.
        user_id (int): Target owner user ID.

    Returns:
        List[Contact]: Matching contacts.
    """
    search = f"%{query}%"
    return (
        db.query(Contact)
        .filter(
            Contact.owner_id == user_id,
            or_(
                Contact.first_name.ilike(search),
                Contact.last_name.ilike(search),
                Contact.email.ilike(search),
            ),
        )
        .all()
    )


def get_upcoming_birthdays(db: Session, user_id: int) -> List[Contact]:
    """Find contacts whose birthdays fall within the next 7 days.

    Args:
        db (Session): Database session.
        user_id (int): Target owner user ID.

    Returns:
        List[Contact]: Contacts with upcoming birthdays.
    """
    today = date.today()
    upcoming_dates = [today + timedelta(days=i) for i in range(8)]

    filter_conditions = [
        (extract("month", Contact.birthday) == d.month) & (extract("day", Contact.birthday) == d.day)
        for d in upcoming_dates
    ]

    return (
        db.query(Contact)
        .filter(Contact.owner_id == user_id, or_(*filter_conditions))
        .all()
    )