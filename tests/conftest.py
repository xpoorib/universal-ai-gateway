import os
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet
import pytest
from fastapi.testclient import TestClient

TEST_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "sqlite:///" + str(Path(TEST_DIR.name) / "test.db")
)
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["SECURE_COOKIES"] = "false"
os.environ["APP_URL"] = "http://testserver"
from gateway.db import Base, engine
from gateway.main import app


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register(c, email="owner@example.com"):
    r = c.post(
        "/api/auth/register",
        json={
            "name": "Test Owner",
            "email": email,
            "password": "a-secure-password-123",
            "organization": "Test Workspace",
        },
    )
    assert r.status_code == 201, r.text
    c.headers["x-csrf-token"] = r.json()["csrf"]
    return r


@pytest.fixture
def owner(client):
    register(client)
    return client


@pytest.fixture
def connected(owner):
    p = owner.post("/api/providers", json={"name": "Local Test", "kind": "mock"}).json()
    assert p["status"] == "unverified"
    assert owner.post("/api/providers/" + p["id"] + "/validate").status_code == 200
    key = owner.post(
        "/api/keys",
        json={"name": "Test", "scopes": ["chat", "models", "usage", "providers"]},
    ).json()
    return owner, p, key
