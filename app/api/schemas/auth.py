"""Auth schemas for OAuth2 authentication flow."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """Register request schema with password validation."""

    email: EmailStr
    password: str = Field(..., min_length=8)
    name: Optional[str] = None

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Require at least one uppercase letter and one digit."""
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v

    class Config:
        json_schema_extra = {
            "example": {
                "email": "user@example.com",
                "password": "SecureP@ss123",
            }
        }


class LoginRequest(BaseModel):
    """OAuth2 login request schema."""

    email: EmailStr
    password: str

    class Config:
        json_schema_extra = {
            "example": {
                "email": "user@example.com",
                "password": "SecureP@ss123",
            }
        }


class TokenResponse(BaseModel):
    """Basic token response schema (compatibility with existing code)."""

    access_token: str
    token_type: str = "bearer"


class RefreshTokenRequest(BaseModel):
    """Request schema for refreshing access tokens.

    Accepts a refresh token to exchange for a new access token.
    The refresh_token can be provided in the request body.

    Example:
        >>> data = RefreshTokenRequest(refresh_token="abc123...")
        >>> # POST to /api/auth/refresh with this payload
    """

    refresh_token: str = Field(
        ...,
        description="The refresh token obtained during login",
    )


class TokenPairResponse(BaseModel):
    """Token pair response schema for OAuth2.

    Returns both access and refresh tokens when user authenticates.
    Access tokens have short expiry (30 min) while refresh tokens
    have extended validity (7 days).

    Usage:
        - Client stores both tokens (refresh token in httpOnly cookie or secure storage)
        - Use access token for API authentication
        - Exchange expired access token using refresh endpoint

    Attributes:
        access_token: Short-lived JWT for API authentication
        refresh_token: Long-lived JWT for obtaining new access tokens
        token_type: OAuth2 token type ("bearer")
        expires_in: Access token validity period in seconds
    """

    access_token: str = Field(..., description="JWT access token (30 min expiry)")
    refresh_token: str = Field(..., description="JWT refresh token (7 day expiry)")
    token_type: str = Field("bearer", description="OAuth2 token type")
    expires_in: int = Field(
        ...,
        description="Access token validity period in seconds",
    )


class RefreshTokenResponse(BaseModel):
    """Response schema for token refresh endpoint.

    Returns new access and refresh tokens after successful refresh.
    Implements token rotation by issuing fresh pairs on each use.

    Attributes:
        access_token: New JWT access token
        refresh_token: New JWT refresh token (old one is invalidated)
        token_type: OAuth2 token type ("bearer")
        expires_in: Access token validity in seconds
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RegisterResponse(BaseModel):
    """Register response schema."""

    user_id: int
    message: str

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": 123,
                "message": "User registered successfully",
            }
        }


class AuthResult(BaseModel):
    """OAuth2 authentication result."""

    success: bool
    message: str = ""


class UserResponse(BaseModel):
    """User profile response model."""

    id: Optional[int] = None
    email: Optional[str] = None
    is_active: Optional[bool] = True
    is_superuser: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class LogoutResponse(BaseModel):
    """Response schema for logout endpoint."""

    status: str = "success"
    message: str = "Logged out successfully"


__all__ = [
    "RegisterRequest",
    "LoginRequest",
    "TokenResponse",
    "RefreshTokenRequest",
    "TokenPairResponse",
    "RefreshTokenResponse",
    "RegisterResponse",
    "AuthResult",
    "UserResponse",
    "LogoutResponse",
]
