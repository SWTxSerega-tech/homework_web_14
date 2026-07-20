"""Functional and integration tests for API endpoints using FastAPI TestClient."""

import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.project.main import app
from src.project.database import Base, get_db
from src.project.auth import create_email_token, create_access_token, create_refresh_token, get_redis_client

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Overrides the default database dependency with an in-memory SQLite session for testing."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


async def override_get_redis():
    """Provides a mocked Redis client dependency override for functional tests."""
    mock_redis = AsyncMock()
    mock_redis.get.return_value = None
    mock_redis.set.return_value = True
    mock_redis.setex.return_value = True
    return mock_redis


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[get_redis_client] = override_get_redis

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    """Fixture to reset database schema automatically before each test execution."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@patch("src.project.mail_services.FastMail.send_message", new_callable=AsyncMock)
def test_full_auth_flow(mock_send_mail):
    """Tests complete authentication workflow, email verification, contact CRUD, and password resets."""
    res_signup = client.post("/auth/signup", json={"email": "testapi@example.com", "password": "password123"})
    assert res_signup.status_code == 201

    res_dup = client.post("/auth/signup", json={"email": "testapi@example.com", "password": "password123"})
    assert res_dup.status_code == 409

    token = create_email_token({"sub": "testapi@example.com"})
    assert client.get(f"/auth/verify/{token}").status_code == 200
    assert client.get(f"/auth/verify/{token}").status_code == 200
    assert client.get("/auth/verify/invalidtoken").status_code == 400

    res_login = client.post("/auth/login", json={"email": "testapi@example.com", "password": "password123"})
    assert res_login.status_code == 201
    tokens = res_login.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    headers = {"Authorization": f"Bearer {access_token}"}

    assert client.post("/auth/refresh", json={"refresh_token": refresh_token}).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": "invalid_refresh_token"}).status_code == 401

    contact_data = {
        "first_name": "Alice",
        "last_name": "Smith",
        "email": "alice@example.com",
        "phone": "+1234567890",
        "birthday": "1995-05-15",
        "additional_data": "Friend"
    }

    res_c = client.post("/contacts", json=contact_data, headers=headers)
    assert res_c.status_code == 201
    c_id = res_c.json()["id"]

    assert client.get("/contacts", headers=headers).status_code == 200
    assert client.get(f"/contacts/{c_id}", headers=headers).status_code == 200
    assert client.get("/contacts/search?query=Alice", headers=headers).status_code == 200
    assert client.get("/contacts/birthdays", headers=headers).status_code == 200

    contact_data["first_name"] = "AliceUpdated"
    assert client.put(f"/contacts/{c_id}", json=contact_data, headers=headers).status_code == 200
    assert client.delete(f"/contacts/{c_id}", headers=headers).status_code == 204

    assert client.post("/auth/request-password-reset", json={"email": "testapi@example.com"}).status_code == 200
    assert client.post("/auth/request-password-reset", json={"email": "nonexistent@example.com"}).status_code == 404
    assert client.get(f"/auth/reset-password-confirm/{token}").status_code == 200
    assert client.get("/auth/reset-password-confirm/invalidtoken").status_code == 400
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "newpassword123"}).status_code == 200
    assert client.post("/auth/reset-password", json={"token": "invalidtoken", "new_password": "newpassword123"}).status_code == 400


@patch("cloudinary.uploader.upload")
def test_avatar_and_unauthorized_cases(mock_upload):
    """Tests avatar upload functionality and response handling for unauthorized/missing resources."""
    mock_upload.return_value = {"secure_url": "http://cloudinary.com/avatar.jpg"}

    client.post("/auth/signup", json={"email": "user2@example.com", "password": "password123"})
    token = create_email_token({"sub": "user2@example.com"})
    client.get(f"/auth/verify/{token}")

    res_login = client.post("/auth/login", json={"email": "user2@example.com", "password": "password123"})
    access_token = res_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    files = {"file": ("avatar.jpg", b"filecontent", "image/jpeg")}
    res_avatar = client.patch("/users/avatar", files=files, headers=headers)
    assert res_avatar.status_code == 200
    assert res_avatar.json()["avatar_url"] == "http://cloudinary.com/avatar.jpg"

    assert client.get("/contacts/999", headers=headers).status_code == 404
    assert client.put("/contacts/999", json={"first_name": "A", "last_name": "B", "email": "a@b.com", "phone": "123", "birthday": "2000-01-01"}, headers=headers).status_code == 404
    assert client.delete("/contacts/999", headers=headers).status_code == 404

    client.post("/auth/signup", json={"email": "unverified@example.com", "password": "password123"})
    res_bad_login = client.post("/auth/login", json={"email": "unverified@example.com", "password": "password123"})
    assert res_bad_login.status_code == 401

    res_invalid_pass = client.post("/auth/login", json={"email": "user2@example.com", "password": "wrongpassword"})
    assert res_invalid_pass.status_code == 401