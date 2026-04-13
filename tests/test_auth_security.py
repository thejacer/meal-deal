"""Authentication and security tests for the Meal Deal application."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.api.routes import auth as auth_module
import app.api.routes.meals as meals_module
from app.core.db import get_session
from app.services.meals_service import MealsService


# ── shared fixtures ──────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def test_engine():
    """In-memory SQLite engine for security tests (StaticPool for shared memory)."""
    import app.models.user  # noqa: F401
    import app.models.token  # noqa: F401
    import app.models.meal  # noqa: F401

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    yield engine
    SQLModel.metadata.drop_all(engine)


@pytest.fixture()
def db_session(test_engine):
    """Database session for a single test."""
    SessionFactory = sessionmaker(bind=test_engine, class_=Session)
    session = SessionFactory()
    yield session
    session.rollback()
    session.close()


@pytest.fixture()
def client(db_session):
    """Test client with the DB session wired in via dependency override."""

    def override_get_session():
        yield db_session

    app.dependency_overrides[auth_module.get_session] = override_get_session
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[meals_module.get_meals_service] = lambda: MealsService(
        db_session
    )
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}


# ── helpers ──────────────────────────────────────────────────────────────────


def _register_and_login(client, email="sec@example.com", password="SecP@ss123"):
    client.post("/auth/register", json={"email": email, "password": password})
    resp = client.post("/auth/login", json={"email": email, "password": password})
    return resp.json()


# ── tests ────────────────────────────────────────────────────────────────────


def test_cannot_create_meal_without_auth(client):
    """Unauthenticated users cannot create meals."""
    response = client.post(
        "/meals",
        json={"title": "Test Meal Without Auth", "meal_type": "lunch"},
    )
    assert response.status_code == 401


def test_list_meals_public(client):
    """Listing meals works without authentication (public endpoint)."""
    response = client.get("/meals")
    assert response.status_code == 200
    data = response.json()
    # Accept either a paginated dict or a plain list
    assert isinstance(data, (dict, list))


def test_update_requires_auth(client):
    """Updating meals requires authentication."""
    response = client.put(
        "/meals/99999",
        json={"title": "Updated Title Without Auth"},
    )
    assert response.status_code == 401


def test_delete_requires_auth(client):
    """Deleting meals requires authentication."""
    response = client.delete("/meals/99999")
    assert response.status_code == 401


def test_logout_works_with_valid_token(client):
    """Logout endpoint works with a valid refresh token."""
    tokens = _register_and_login(client)
    response = client.post(
        "/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_multiple_unauthenticated_requests(client):
    """Multiple unauthenticated requests return appropriate status codes."""
    # Public endpoint — should succeed
    assert client.get("/meals").status_code == 200

    # Protected endpoints — should fail
    assert (
        client.post("/meals", json={"title": "x", "meal_type": "lunch"}).status_code
        == 401
    )
    assert client.put("/meals/1", json={"title": "x"}).status_code == 401
    assert client.delete("/meals/1").status_code == 401


def test_cannot_modify_other_users_meal(client):
    """Users cannot modify other users' meals (403 ownership check)."""
    from app.api.deps import get_current_user, get_optional_current_user

    # Create meal as user 1
    app.dependency_overrides[get_current_user] = lambda: 1
    app.dependency_overrides[get_optional_current_user] = lambda: 1
    with TestClient(app) as c1:
        created = c1.post(
            "/meals", json={"title": "Owner's Meal", "meal_type": "lunch"}
        ).json()

    # Try to update as user 2
    app.dependency_overrides[get_current_user] = lambda: 2
    app.dependency_overrides[get_optional_current_user] = lambda: 2
    with TestClient(app) as c2:
        resp = c2.put(f"/meals/{created['id']}", json={"title": "Hijacked"})

    app.dependency_overrides = {}
    assert resp.status_code == 403


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
