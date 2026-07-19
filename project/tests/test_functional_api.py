import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.project.main import app
from src.project.database import Base, get_db
from src.project.auth import create_access_token

SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="module")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="module")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    del app.dependency_overrides[get_db]

@pytest.fixture(scope="module")
def token():
    return create_access_token(data={"sub": "user@example.com"})

def test_get_contacts_unauthorized(client):
    response = client.get("/contacts")
    assert response.status_code == 401

def test_create_contact(client, token, db_session):
    from src.project.models import User
    user = User(email="user@example.com", hashed_password="fake", is_verified=True)
    db_session.add(user)
    db_session.commit()

    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "first_name": "Alice",
        "last_name": "Smith",
        "email": "alice@example.com",
        "phone": "+380501112233",
        "birthday": "1995-05-15"
    }
    response = client.post("/contacts", json=payload, headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["first_name"] == "Alice"
    assert "id" in data