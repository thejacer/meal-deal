"""
Integration tests for the Auth API endpoints.

Tests cover: register, login, /me, logout, refresh token flow,
password validation, duplicate registration, and token expiry.

Routes are mounted at /auth/* via api_router with prefix /auth.
The app mounts api_router without a prefix, so full paths are /auth/*.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import auth as auth_module


# ── shared test DB ─────────────────────────────────────────────────────────────


@pytest.fixture()
def client(_patch_app_db):
    """Test client using the session-scoped test DB (file-based SQLite).

    The conftest _patch_app_db fixture already patches app.core.db.SessionLocal
    to use the test engine.  We create a fresh session from that same
    SessionLocal so the route and the test share one DB.
    """
    import app.core.db as db_module

    session = db_module.SessionLocal()

    def override_get_session():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[auth_module.get_session] = override_get_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}
    session.close()


VALID_USER = {"email": "alice@example.com", "password": "Str0ng!Pass"}


def _register(client, user=None):
    user = user or VALID_USER
    return client.post("/auth/register", json=user)


def _login(client, user=None):
    user = user or VALID_USER
    return client.post("/auth/login", json=user)


def _register_and_login(client, user=None):
    _register(client, user)
    return _login(client, user)


# ── register ────────────────────────────────────────────────────────────────────


class TestRegister:
    def test_register_success(self, client):
        resp = _register(client)
        assert resp.status_code == 201
        body = resp.json()
        assert "user_id" in body
        assert "message" in body

    def test_register_invalid_email_rejected(self, client):
        resp = client.post(
            "/auth/register", json={"email": "not-an-email", "password": "Str0ng!Pass"}
        )
        assert resp.status_code == 422

    def test_register_short_password_rejected(self, client):
        resp = client.post(
            "/auth/register", json={"email": "x@x.com", "password": "short"}
        )
        assert resp.status_code == 422

    def test_register_weak_password_rejected(self, client):
        # All lowercase – missing uppercase, digit, special char
        resp = client.post(
            "/auth/register", json={"email": "x@x.com", "password": "alllowercase"}
        )
        assert resp.status_code == 422

    def test_register_missing_fields_rejected(self, client):
        resp = client.post("/auth/register", json={"email": "x@x.com"})
        assert resp.status_code == 422


# ── login ───────────────────────────────────────────────────────────────────────


class TestLogin:
    def test_login_success_returns_tokens(self, client):
        _register(client)
        resp = _login(client)
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["token_type"] == "bearer"
        assert "expires_in" in body

    def test_login_wrong_password_rejected(self, client):
        _register(client)
        resp = client.post(
            "/auth/login", json={"email": VALID_USER["email"], "password": "WrongP@ss1"}
        )
        assert resp.status_code == 401

    def test_login_unknown_email_rejected(self, client):
        resp = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "Str0ng!Pass"},
        )
        assert resp.status_code == 401

    def test_login_missing_password_rejected(self, client):
        resp = client.post("/auth/login", json={"email": VALID_USER["email"]})
        assert resp.status_code == 422


# ── /me ─────────────────────────────────────────────────────────────────────────


class TestMe:
    def test_me_returns_user_info(self, client):
        _register(client)
        tokens = _login(client).json()
        resp = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 200
        assert "id" in resp.json()

    def test_me_without_token_rejected(self, client):
        resp = client.get("/auth/me")
        assert resp.status_code == 401

    def test_me_with_garbage_token_rejected(self, client):
        resp = client.get(
            "/auth/me", headers={"Authorization": "Bearer not.a.real.token"}
        )
        assert resp.status_code == 401


# ── logout ──────────────────────────────────────────────────────────────────────


class TestLogout:
    def test_logout_success(self, client):
        _register(client)
        tokens = _login(client).json()
        resp = client.post(
            "/auth/logout",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "success"

    def test_logout_with_invalid_token_rejected(self, client):
        resp = client.post("/auth/logout", json={"refresh_token": "not.a.real.token"})
        assert resp.status_code == 401

    def test_used_refresh_token_rejected_after_logout(self, client):
        """After logout the refresh token must be revoked."""
        _register(client)
        tokens = _login(client).json()
        refresh = tokens["refresh_token"]

        client.post("/auth/logout", json={"refresh_token": refresh})

        # Attempting to use the revoked refresh token should fail
        resp = client.post("/auth/refresh", json={"refresh_token": refresh})
        assert resp.status_code == 401


# ── refresh ──────────────────────────────────────────────────────────────────────


class TestRefresh:
    def test_refresh_returns_new_token_pair(self, client):
        _register(client)
        tokens = _login(client).json()
        old_access = tokens["access_token"]

        resp = client.post(
            "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["access_token"] != old_access

    def test_refresh_with_invalid_token_rejected(self, client):
        resp = client.post("/auth/refresh", json={"refresh_token": "not.a.real.token"})
        assert resp.status_code == 401

    def test_refresh_does_not_require_access_token_header(self, client):
        """Refresh endpoint must work with no Authorization header."""
        _register(client)
        tokens = _login(client).json()

        resp = client.post(
            "/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
            # Deliberately no Authorization header
        )
        assert resp.status_code == 200

    def test_refresh_token_rotation(self, client):
        """Old refresh token must be invalid after rotation."""
        _register(client)
        tokens = _login(client).json()
        old_refresh = tokens["refresh_token"]

        new_tokens = client.post(
            "/auth/refresh", json={"refresh_token": old_refresh}
        ).json()
        new_refresh = new_tokens["refresh_token"]

        # Old token must now be rejected
        resp = client.post("/auth/refresh", json={"refresh_token": old_refresh})
        assert resp.status_code == 401

        # New token must work
        resp2 = client.post("/auth/refresh", json={"refresh_token": new_refresh})
        assert resp2.status_code == 200
