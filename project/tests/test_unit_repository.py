import unittest
from unittest.mock import MagicMock
from datetime import date
from sqlalchemy.orm import Session
from src.project.models import Contact, User
from src.project.schemas import ContactCreate, ContactUpdate, UserCreate
import src.project.crud as crud

class TestCRUD(unittest.TestCase):

    def setUp(self):
        self.session = MagicMock(spec=Session)
        self.user_id = 1

    def test_get_user_by_email_found(self):
        user = User(id=1, email="test@example.com")
        self.session.query().filter().first.return_value = user
        result = crud.get_user_by_email(db=self.session, email="test@example.com")
        self.assertEqual(result, user)

    def test_get_user_by_email_not_found(self):
        self.session.query().filter().first.return_value = None
        result = crud.get_user_by_email(db=self.session, email="wrong@example.com")
        self.assertIsNone(result)

    def test_create_user(self):
        user_data = UserCreate(email="new@example.com", password="password123")
        result = crud.create_user(db=self.session, user_data=user_data)
        self.assertEqual(result.email, "new@example.com")
        self.assertTrue(self.session.add.called)
        self.assertTrue(self.session.commit.called)

    def test_get_contacts(self):
        contacts = [Contact(id=1, user_id=self.user_id), Contact(id=2, user_id=self.user_id)]
        self.session.query().filter().offset().limit().all.return_value = contacts
        result = crud.get_contacts(db=self.session, user_id=self.user_id)
        self.assertEqual(result, contacts)

    def test_get_contact_by_id_found(self):
        contact = Contact(id=1, user_id=self.user_id)
        self.session.query().filter().first.return_value = contact
        result = crud.get_contact_by_id(db=self.session, contact_id=1, user_id=self.user_id)
        self.assertEqual(result, contact)

    def test_create_contact(self):
        contact_data = ContactCreate(
            first_name="John", last_name="Doe", email="john@example.com",
            phone="123456789", birthday=date(1990, 1, 1), additional_data=None
        )
        result = crud.create_contact(db=self.session, contact=contact_data, user_id=self.user_id)
        self.assertEqual(result.first_name, "John")
        self.assertEqual(result.user_id, self.user_id)

    def test_update_contact_found(self):
        contact_data = ContactUpdate(
            first_name="Jane", last_name="Doe", email="jane@example.com",
            phone="987654321", birthday=date(1990, 1, 1), additional_data="Updated"
        )
        existing_contact = Contact(id=1, first_name="John", user_id=self.user_id)
        self.session.query().filter().first.return_value = existing_contact
        result = crud.update_contact(db=self.session, contact_id=1, contact_data=contact_data, user_id=self.user_id)
        self.assertEqual(result.first_name, "Jane")

    def test_update_contact_not_found(self):
        contact_data = ContactUpdate(
            first_name="Jane", last_name="Doe", email="jane@example.com",
            phone="987654321", birthday=date(1990, 1, 1), additional_data=None
        )
        self.session.query().filter().first.return_value = None
        result = crud.update_contact(db=self.session, contact_id=1, contact_data=contact_data, user_id=self.user_id)
        self.assertIsNone(result)

    def test_delete_contact_found(self):
        existing_contact = Contact(id=1, user_id=self.user_id)
        self.session.query().filter().first.return_value = existing_contact
        result = crud.delete_contact(db=self.session, contact_id=1, user_id=self.user_id)
        self.assertEqual(result, existing_contact)
        self.assertTrue(self.session.delete.called)

    def test_delete_contact_not_found(self):
        self.session.query().filter().first.return_value = None
        result = crud.delete_contact(db=self.session, contact_id=1, user_id=self.user_id)
        self.assertIsNone(result)

if __name__ == "__main__":
    unittest.main()