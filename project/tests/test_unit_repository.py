"""Unit tests for database access functions in the repository/CRUD layer (crud.py)."""

import unittest
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.project.database import Base
from src.project.models import User, Contact
from src.project.schemas import UserCreate, ContactCreate, ContactUpdate
import src.project.crud as crud


class TestCRUD(unittest.TestCase):
    """Test suite verifying direct CRUD database operations."""

    def setUp(self):
        """Sets up an isolated in-memory SQLite database session before each test."""
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        Session = sessionmaker(bind=self.engine)
        self.session = Session()

    def tearDown(self):
        """Closes session and drops all tables after each test completes."""
        self.session.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_create_and_get_user(self):
        """Tests user creation and retrieval by email address."""
        user_data = UserCreate(email="test@example.com", password="password123")
        user = crud.create_user(self.session, user_data)
        self.assertEqual(user.email, "test@example.com")

        found_user = crud.get_user_by_email(self.session, "test@example.com")
        self.assertIsNotNone(found_user)
        self.assertEqual(found_user.id, user.id)

    def test_user_operations(self):
        """Tests user field updates such as refresh tokens, email verification, avatar URLs, and password resets."""
        user_data = UserCreate(email="user2@example.com", password="password123")
        user = crud.create_user(self.session, user_data)

        crud.update_user_refresh_token(self.session, user, "token123")
        self.assertEqual(user.refresh_token, "token123")

        crud.verify_user_email(self.session, user)
        self.assertTrue(user.is_verified)

        crud.update_user_avatar(self.session, user, "http://avatar.url")
        self.assertEqual(user.avatar_url, "http://avatar.url")

        crud.reset_user_password(self.session, user, "new_hashed_password")
        self.assertEqual(user.hashed_password, "new_hashed_password")

    def test_contact_crud(self):
        """Tests creating, fetching, searching, updating, and deleting contact records."""
        user_data = UserCreate(email="contacts_owner@example.com", password="password123")
        user = crud.create_user(self.session, user_data)

        c_data = ContactCreate(
            first_name="John",
            last_name="Doe",
            email="john@example.com",
            phone="1234567890",
            birthday=date(1990, 1, 1),
            additional_data="Note"
        )
        contact = crud.create_contact(self.session, c_data, user.id)
        self.assertEqual(contact.first_name, "John")

        contacts = crud.get_contacts(self.session, user.id)
        self.assertEqual(len(contacts), 1)

        single = crud.get_contact_by_id(self.session, contact.id, user.id)
        self.assertIsNotNone(single)

        search_res = crud.search_contacts(self.session, "John", user.id)
        self.assertEqual(len(search_res), 1)

        birthdays = crud.get_upcoming_birthdays(self.session, user.id)
        self.assertIsInstance(birthdays, list)

        u_data = ContactUpdate(
            first_name="Jane",
            last_name="Doe",
            email="jane@example.com",
            phone="1234567890",
            birthday=date(1990, 1, 1),
            additional_data="Updated"
        )
        updated = crud.update_contact(self.session, contact.id, u_data, user.id)
        self.assertEqual(updated.first_name, "Jane")

        deleted = crud.delete_contact(self.session, contact.id, user.id)
        self.assertIsNotNone(deleted)
        self.assertIsNone(crud.get_contact_by_id(self.session, contact.id, user.id))

        self.assertIsNone(crud.update_contact(self.session, 999, u_data, user.id))
        self.assertIsNone(crud.delete_contact(self.session, 999, user.id))