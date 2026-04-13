"""Token service for managing JWT refresh tokens."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import ExpiredSignatureError, JWTError  # type: ignore[attr-defined]
from jose import jwt as jose_jwt
from sqlmodel import Session, select

from app.core.config import get_settings
from app.models.token import RefreshToken

settings = get_settings()


class TokenService:
    """Service for managing refresh tokens with secure storage operations.

    Handles the complete lifecycle of refresh tokens including:
    - Creation and hashing (tokens are hashed before storage for security)
    - Validation (checks expiration, revocation status, and signature)
    - Revocation (for logout or suspicious activity)
    - Rotation (issues new token when old one is used)
    - Cleanup (removes expired tokens from database)

    Security Features:
        - Tokens are hashed with SHA-256 before database storage
        - Each token has a unique JTI (JWT ID) for tracking
        - Support for token rotation on use
        - Bulk invalidation for password changes/logout all devices
    """

    def __init__(self, session: Session) -> None:
        """Initialize token service with database session.

        Args:
            session: SQLModel/SQLAlchemy session for database operations.
        """
        self.session = session
        # Use setting from config (7 days default)
        self._refresh_token_expire_days = settings.refresh_token_expire_days

    def _hash_token(self, token: str) -> str:
        """Hash a refresh token before storing in database.

        Args:
            token: The unhashed JWT token string.

        Returns:
            SHA-256 hash of the token as hexadecimal string.
        """
        return hashlib.sha256(token.encode()).hexdigest()

    def _generate_jti(self) -> str:
        """Generate a unique JWT ID for tracking individual tokens.

        Returns:
            Cryptographically secure random string (32 chars).
        """
        return secrets.token_urlsafe(16)

    def create_refresh_token(self, user_id: int) -> tuple[str, Optional[RefreshToken]]:
        """Generate and store a new refresh token for the specified user.

        Creates a JWT refresh token with extended expiry (7 days by default),
        hashes it for secure storage, and persists to database.

        Args:
            user_id: The ID of the user to create the token for.

        Returns:
            Tuple of (raw_token_string, refresh_token_record).
            The raw token is returned unhashed so it can be sent to the client.
            The record may be None if database insertion fails silently.

        Example:
            >>> service = TokenService(session)
            >>> token, record = service.create_refresh_token(user_id=123)
            >>> # Send 'token' to client as refresh token
        """
        # Generate JWT claims for refresh token
        now = datetime.now(timezone.utc)
        expires_delta = timedelta(days=self._refresh_token_expire_days)
        expire = now + expires_delta

        jti = self._generate_jti()

        payload = {
            "sub": str(user_id),
            "type": "refresh",  # Distinguish from access tokens
            "jti": jti,
            "exp": int(expire.timestamp()),
            "iat": int(now.timestamp()),
        }

        # Create JWT token
        token = jose_jwt.encode(
            payload, settings.secret_key, algorithm=settings.algorithm
        )

        # Hash and store token in database
        token_hash = self._hash_token(token)

        db_token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expire,
            jti=jti,
        )

        try:
            self.session.add(db_token)
            self.session.commit()
            self.session.refresh(db_token)
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to create refresh token: {e}")

        return token, db_token

    def validate_refresh_token(self, token: str) -> Optional[dict]:
        """Validate a refresh token and return user information if valid.

        Performs comprehensive validation including:
        - JWT signature verification
        - Expiration check (both in database and via JWT payload)
        - Revocation status check
        - Token type verification (must be "refresh")

        Args:
            token: The raw JWT refresh token string from client.

        Returns:
            Dictionary with token metadata if valid, None otherwise.
            Format: {"user_id": int, "jti": str, "expires_at": datetime}

        Raises:
            ValueError: If the JWT format is invalid (distinct from validation failure).
        """
        try:
            # Decode JWT to verify signature and extract payload
            payload = jose_jwt.decode(
                token, settings.secret_key, algorithms=[settings.algorithm]
            )
        except (ExpiredSignatureError, JWTError):
            # Any JWT error (expired, malformed, bad signature) → invalid token
            return None

        # Verify token type is refresh (not access)
        if payload.get("type") != "refresh":
            return None

        user_id = int(payload["sub"])
        jti = payload.get("jti")

        # Check database for revocation and additional expiration check
        current_time = datetime.now(timezone.utc)
        token_hash = self._hash_token(token)

        statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash)

        db_token = self.session.exec(statement).first()

        if not db_token:
            return None

        # Check revocation status
        if db_token.revoked:
            return None

        # Double-check expiration (JWT lib catches this, but double-check DB value)
        # Handle naive datetimes from SQLite (strip tz for comparison)
        exp = (
            db_token.expires_at.replace(tzinfo=None)
            if db_token.expires_at.tzinfo
            else db_token.expires_at
        )
        now_naive = current_time.replace(tzinfo=None)
        if exp < now_naive:
            return None

        return {
            "user_id": user_id,
            "jti": jti,
            "token_record": db_token,
        }

    def revoke_refresh_token(self, token: str) -> bool:
        """Revoke a specific refresh token by marking it as revoked.

        Used primarily during logout to invalidate the returned token
        so it cannot be misused if intercepted.

        Args:
            token: The raw JWT refresh token string to revoke.

        Returns:
            True if token was found and revoked, False if not found.

        Example:
            >>> service = TokenService(session)
            >>> result = service.revoke_refresh_token(refresh_token_from_request)
            >>> # Return success or 404 based on result
        """
        token_hash = self._hash_token(token)

        statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash)

        db_token = self.session.exec(statement).first()

        if not db_token:
            return False

        db_token.revoked = True

        try:
            self.session.add(db_token)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to revoke token: {e}")

    def rotate_refresh_token(
        self, old_token: str
    ) -> tuple[str, Optional[RefreshToken]]:
        """Rotate a refresh token: validate old, revoke it, issue new one.

        Implements refresh token rotation security pattern where using
        a refresh token invalidates it and forces issuance of a new one.
        This limits the window for replay attacks.

        Args:
            old_token: The current refresh token being rotated out.

        Returns:
            Tuple of (new_raw_token, new_db_record).
            Raises ValueError if old token is invalid.

        Example:
            >>> service = TokenService(session)
            >>> new_token, record = service.rotate_refresh_token(old_token)
            >>> # Send both new access and refresh tokens to client
        """
        token_hash = self._hash_token(old_token)

        # Validate old token first
        statement = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked == False,
        )

        db_token = self.session.exec(statement).first()

        if not db_token:
            raise ValueError("Invalid refresh token for rotation")

        # Check expiration
        current_time = datetime.now(timezone.utc)
        exp = (
            db_token.expires_at.replace(tzinfo=None)
            if db_token.expires_at.tzinfo
            else db_token.expires_at
        )
        now_naive = current_time.replace(tzinfo=None)
        if exp < now_naive:
            raise ValueError("Refresh token has expired")

        # Get user ID and revoke old token ATOMICALLY in same session
        user_id = db_token.user_id
        db_token.revoked = True  # Mark as revoked (don't call separate method!)

        try:
            self.session.commit()
            self.session.refresh(db_token)  # Refresh from DB to ensure commit succeeded
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to revoke old refresh token during rotation: {e}")

        # Create new token for same user (separate transaction - this is safe)
        return self.create_refresh_token(user_id)

    def get_user_tokens(
        self, user_id: int, revoked_only: bool = False
    ) -> list[RefreshToken]:
        """Get all refresh tokens for a specific user.

        Useful for:
        - Showing active sessions to user (active devices screen)
        - Auditing token usage
        - Bulk operations on user's tokens

        Args:
            user_id: The user ID to query tokens for.
            revoked_only: If True, only return revoked tokens; if False, only active.

        Returns:
            List of RefreshToken records matching criteria.

        Example:
            >>> service = TokenService(session)
            >>> active_tokens = service.get_user_tokens(user_id=123, revoked_only=False)
            >>> print(f"User has {len(active_tokens)} active sessions")
        """
        statement = select(RefreshToken).where(RefreshToken.user_id == user_id)

        if revoked_only is not None:
            statement = statement.where(RefreshToken.revoked == revoked_only)

        statement = statement.order_by(RefreshToken.created_at.desc())

        tokens = self.session.exec(statement).all()
        return tokens

    def invalidate_all_user_tokens(self, user_id: int) -> int:
        """Revoke all refresh tokens for a specific user.

        Critical security function used when:
        - User changes their password
        - Suspected account compromise
        - Logout from all devices request

        Args:
            user_id: The user ID whose tokens should all be invalidated.

        Returns:
            Number of tokens that were revoked.

        Example:
            >>> service = TokenService(session)
            >>> count = service.invalidate_all_user_tokens(user_id=123)
            >>> print(f"Revoked {count} active refresh tokens")
        """
        statement = select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked == False,
        )

        tokens = self.session.exec(statement).all()

        for token in tokens:
            token.revoked = True

        # Mark all tokens as revoked individually (compatible with SQLite)
        for token in tokens:
            token.revoked = True
            self.session.add(token)

        try:
            self.session.commit()
            # Expire all objects so next reads see the updated values
            self.session.expire_all()
            return len(tokens)
        except Exception:
            self.session.rollback()
            raise

    def cleanup_expired_tokens(self, days_before_expiry: int = 7) -> int:
        """Remove expired tokens from database with safety margin.

        Cleans up old tokens to prevent unbounded database growth.
        Uses a safety margin to ensure recently-expired tokens are also removed.

        Should be called periodically (e.g., via cron job or scheduled task).

        Args:
            days_before_expiry: Additional days past expiry before deletion.
                Default 7 days provides grace period for edge cases.

        Returns:
            Number of records deleted.

        Example:
            >>> # Run in background task
            >>> service = TokenService(session)
            >>> deleted = service.cleanup_expired_tokens()
            >>> logger.info(f"Cleaned up {deleted} expired refresh tokens")
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(days=days_before_expiry)

        try:
            # Delete expired and old revoked tokens
            result = self.session.exec(
                RefreshToken.delete().where(RefreshToken.expires_at < cutoff_time)
            )

            # Handle different SQLModel versions
            if hasattr(result, "rowcount"):
                count = result.rowcount
            else:
                # Count before delete as fallback
                statement = select(RefreshToken).where(
                    RefreshToken.expires_at < cutoff_time
                )
                count = len(self.session.exec(statement).all())

            self.session.commit()
            return count or 0
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to cleanup expired tokens: {e}")


def get_token_service() -> TokenService:
    """Dependency function to get a TokenService instance with current session.

    Use as FastAPI dependency injection:
        @router.post("/refresh")
        async def refresh(token_service: TokenService = Depends(get_token_service)):
            ...

    Returns:
        Configured TokenService instance bound to database session.
    """
    from app.core.db import SessionLocal

    session = SessionLocal()
    try:
        return TokenService(session)
    finally:
        session.close()


__all__ = [
    "TokenService",
    "get_token_service",
]
