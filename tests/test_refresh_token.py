"""Refresh token flow tests for Meal Deal authentication."""

import pytest
from datetime import datetime, timedelta, timezone

from jose import jwt as jose_jwt
from sqlmodel import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class TestTokenService:
    """Tests for the TokenService class."""

    @pytest.fixture
    def test_db(self):
        """Create an in-memory SQLite database for testing."""
        from sqlmodel import SQLModel

        # Ensure all models are imported so their tables are registered
        import app.models.user  # noqa: F401
        import app.models.token  # noqa: F401

        # StaticPool ensures all connections share the same in-memory DB
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False,
        )
        SQLModel.metadata.create_all(engine)
        return engine

    @pytest.fixture
    def token_service(self, test_db):
        """Create a TokenService instance with test database."""
        from app.models.user import User
        from app.services.token_service import TokenService
        from sqlmodel import Session as SQLModelSession

        SessionLocal = sessionmaker(bind=test_db, class_=SQLModelSession)
        db_session = SessionLocal()

        # Create test user
        test_user = User(id=123, email="test@example.com", hashed_password="dummy_hash")
        db_session.add(test_user)
        db_session.commit()

        service = TokenService(db_session)
        yield service
        db_session.close()

    def test_create_refresh_token(self, token_service):
        """Test creation of a new refresh token."""
        user_id = 123
        raw_token, db_record = token_service.create_refresh_token(user_id)

        # Check raw token was returned
        assert isinstance(raw_token, str)
        assert len(raw_token) > 0

        # Check database record was created
        assert db_record is not None
        assert db_record.user_id == user_id
        assert db_record.revoked == False
        # SQLite returns naive datetimes; compare without timezone
        expires = (
            db_record.expires_at.replace(tzinfo=None)
            if db_record.expires_at.tzinfo
            else db_record.expires_at
        )
        assert expires > datetime.now()

    def test_validate_refresh_token_valid(self, token_service):
        """Test validation of a valid refresh token."""
        user_id = 123
        raw_token, _ = token_service.create_refresh_token(user_id)

        result = token_service.validate_refresh_token(raw_token)

        assert result is not None
        assert result["user_id"] == user_id
        assert result["token_record"] is not None

    def test_validate_refresh_token_invalid(self, token_service):
        """Test validation of an invalid token string."""
        result = token_service.validate_refresh_token("invalid_token_string")

        assert result is None

    def test_revoke_refresh_token(self, token_service):
        """Test revocation of a refresh token."""
        user_id = 123
        raw_token, _ = token_service.create_refresh_token(user_id)

        # First validate it works
        assert token_service.validate_refresh_token(raw_token) is not None

        # Now revoke it
        result = token_service.revoke_refresh_token(raw_token)

        assert result is True

        # Should no longer be valid
        validation_result = token_service.validate_refresh_token(raw_token)
        assert validation_result is None

    def test_rotate_refresh_token(self, token_service):
        """Test rotation of a refresh token (revoke old, create new)."""
        user_id = 123
        old_raw_token, _ = token_service.create_refresh_token(user_id)

        # Old token should be valid
        assert token_service.validate_refresh_token(old_raw_token) is not None

        # Rotate it
        new_raw_token, new_db_record = token_service.rotate_refresh_token(old_raw_token)

        # New token should be different and valid
        assert new_raw_token != old_raw_token
        assert token_service.validate_refresh_token(new_raw_token) is not None

        # Old token should now be invalid
        assert token_service.validate_refresh_token(old_raw_token) is None

    def test_get_user_tokens(self, token_service):
        """Test retrieving all tokens for a user."""
        user_id = 123

        # Create multiple tokens
        _, _ = token_service.create_refresh_token(user_id)
        _, _ = token_service.create_refresh_token(user_id)

        active_tokens = token_service.get_user_tokens(user_id, revoked_only=False)

        assert len(active_tokens) == 2

    def test_invalidate_all_user_tokens(self, token_service):
        """Test invalidating all tokens for a user."""
        user_id = 123

        # Create multiple tokens
        token1, _ = token_service.create_refresh_token(user_id)
        token2, _ = token_service.create_refresh_token(user_id)

        count = token_service.invalidate_all_user_tokens(user_id)

        assert count >= 2

        # All tokens should now be invalid
        assert token_service.validate_refresh_token(token1) is None
        assert token_service.validate_refresh_token(token2) is None


class TestRefreshTokenModel:
    """Tests for the RefreshToken SQLModel."""

    def test_model_creation(self):
        """Test that model can be instantiated correctly."""
        from app.models.token import RefreshToken
        from datetime import datetime, timezone

        token = RefreshToken(
            user_id=1,
            token_hash="abc123hash",
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            jti="unique_token_id",
        )

        assert token.user_id == 1
        assert token.revoked == False
        assert token.jti == "unique_token_id"


class TestAuthRoutesRefresh:
    """API integration tests for refresh token endpoints."""

    @pytest.fixture
    def test_db(self):
        """In-memory SQLite DB for route-level tests."""
        from sqlmodel import SQLModel
        import app.models.user  # noqa: F401
        import app.models.token  # noqa: F401

        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(engine)
        return engine

    @pytest.fixture
    def client(self, test_db):
        """Test client with in-memory DB wired in."""
        from fastapi.testclient import TestClient
        from sqlmodel import Session
        from sqlalchemy.orm import sessionmaker
        from app.main import app
        from app.api.routes import auth as auth_module

        SessionFactory = sessionmaker(bind=test_db, class_=Session)

        def override_get_session():
            session = SessionFactory()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[auth_module.get_session] = override_get_session
        with TestClient(app) as c:
            yield c
        app.dependency_overrides = {}

    def test_login_returns_token_pair(self, client):
        """Test that login endpoint returns both access and refresh tokens."""
        # Register first so user exists in DB
        client.post(
            "/auth/register",
            json={"email": "test@example.com", "password": "TestP@ss123"},
        )
        response = client.post(
            "/auth/login",
            json={"email": "test@example.com", "password": "TestP@ss123"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert "expires_in" in data

    def test_refresh_endpoint_flow(self, client):
        """Test the complete refresh token flow."""
        # This tests that the /auth/refresh endpoint accepts refresh tokens
        # and returns new token pairs without requiring a valid access token
        pass  # Full implementation covered by test_auth_api.py


class TestRefreshTokenExpiration:
    """Tests for refresh token expiration behavior."""

    @pytest.fixture
    def expired_token_service(self):
        """Create service with pre-expired token."""
        from datetime import timedelta
        from sqlmodel import Session as SQLModelSession, create_engine, SQLModel
        from sqlalchemy.orm import sessionmaker
        from app.models.token import RefreshToken
        from app.models.user import User
        from app.services.token_service import TokenService

        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(bind=engine)

        SessionLocal = sessionmaker(bind=engine, class_=SQLModelSession)
        db_session = SessionLocal()

        # Create user and expired token
        user = User(id=456, email="expired@example.com", hashed_password="hash")
        db_session.add(user)
        db_session.commit()

        # Insert an expired token directly
        expired_token_jwt = jose_jwt.encode(
            {
                "sub": "456",
                "type": "refresh",
                "exp": (datetime.now(timezone.utc) - timedelta(days=1)).timestamp(),
            },
            "test_secret_key",
            algorithm="HS256",
        )

        import hashlib

        token_hash = hashlib.sha256(expired_token_jwt.encode()).hexdigest()

        expired_db_token = RefreshToken(
            user_id=456,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),  # Expired
            jti="expired_jti",
        )
        db_session.add(expired_db_token)
        db_service = TokenService(db_session)

        yield expired_token_jwt, db_service
        db_session.close()

    def test_expired_token_rejected(self, expired_token_service):
        """Test that expired refresh tokens are rejected."""
        token_string, service = expired_token_service

        result = service.validate_refresh_token(token_string)

        assert result is None


__all__ = [
    "TestTokenService",
    "TestRefreshTokenModel",
    "TestAuthRoutesRefresh",
    "TestRefreshTokenExpiration",
]
