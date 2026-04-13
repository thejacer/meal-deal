"""Refresh token model for JWT authentication."""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class RefreshToken(SQLModel, table=True):
    """Refresh token storage model.

    Stores refresh tokens in the database for:
    - Token revocation support (logout invalidates refresh token)
    - Token rotation (issue new refresh token when old one is used)
    - User-specific token management (invalidate all on password change)

    Database Constraints:
        - unique token value for fast lookups and deduplication
        - indexed user_id for efficient per-user queries
        - indexed expires_at for expiration cleanup operations
    """

    __tablename__ = "refresh_tokens"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    token_hash: str = Field(unique=True, index=True, max_length=1000)
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    revoked: bool = Field(default=False, index=True)
    jti: Optional[str] = Field(default=None, index=True, max_length=256)

    @staticmethod
    def get_current_utc() -> datetime:
        """Get current UTC datetime for consistency."""
        return datetime.now(timezone.utc)


class RefreshTokenDB(RefreshToken):
    """Refresh token model with all database fields (for SQLAlchemy operations)."""

    # Inherit from RefreshToken - SQLModel handles table mapping automatically


class RefreshTokenCreate(SQLModel):
    """Schema for creating a refresh token entry."""

    user_id: int
    token_hash: str
    expires_at: datetime
    jti: Optional[str] = None


class RefreshTokenUpdate(SQLModel):
    """Schema for updating a refresh token entry."""

    revoked: Optional[bool] = None


__all__ = [
    "RefreshToken",
    "RefreshTokenDB",
    "RefreshTokenCreate",
    "RefreshTokenUpdate",
]
