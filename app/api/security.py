"""OAuth2 OAuth2PasswordBearer dependencies for authentication."""

from typing import Optional, Union

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from app.core.config import get_settings

settings = get_settings()


# OAuth2 Password Bearer scheme (production-ready FastAPI v0.114+ compatible)
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login",
    auto_error=True
)


class AuthenticationError(Exception):
    """Base authentication error class with custom error handling."""

    def __init__(
        self,
        code: str = "INVALID_TOKEN",
        message: str = "Invalid or expired token",
        retry_after_seconds: int = 0,
    ) -> None:
        """Initialize AuthenticationError.
        
        Args:
            code: Error code identifier (e.g., INVALID_TOKEN, EXPIRED).
            message: Human readable error description.
            retry_after_seconds: Seconds client should wait before retrying.
        """
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


class TokenValidationError(AuthenticationError):
    """Custom error for JWT validation failures."""

    def __init__(self, message: str = "Token validation failed") -> None:
        """Initialize with default token validation error."""
        super().__init__("INVALID_TOKEN", message)


# OAuth2 error codes mapping
ERROR_CODES = [
    "invalid_token",
    "expired_token",
    "invalid_credentials",
    "access_denied",
]

ERROR_MESSAGES = {
    "invalid_token": "Invalid token format or content. Please re-login.",
    "expired_token": "Token has expired. Please try again after expiry time.",
    "missing_original_credentials": "The required action is denied due to validation failure.",
    "access_denied": "Access denied for this authentication flow.",
}


def get_custom_error(error_code: str) -> AuthenticationError:
    """Get custom error message mapping for OAuth2 standards.
    
    Args:
        error_code: Standardized OAuth2 error code string.

    Returns:
        AuthenticationError instance with appropriate context and code.

    Raises:
        ValueError: If invalid error code provided.
    """
    if not error_code or not isinstance(error_code, (list, str)):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid error code"
        )

    is_valid = error_code in ERROR_CODES

    return AuthenticationError(code=error_code)


async def get_oauth2_token(
    credentials: Union[str, OAuth2PasswordBearer] = Depends(oauth2_scheme),
):
    """Get OAuth2 bearer token from request.

    Args:
        credentials: OAuth2 bearer token string from authorization header.

    Returns:
        Raw token string without "Bearer" prefix.

    Raises:
        HTTPException: If credentials are invalid or missing (401).
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ERROR_MESSAGES.get("access_denied", "Authentication required")
        )

    # Extract raw token string (strip "Bearer " prefix)
    if isinstance(credentials, str):
        token = credentials[7:] if credentials.startswith("Bearer ") else credentials
    elif hasattr(credentials, "credentials"):
        credential_value = credentials.credentials
        token = (
            credential_value[7:]
            if credential_value and credential_value.startswith("Bearer ")
            else credential_value or ""
        )
    else:
        raise AuthenticationError(
            code="INVALID_TOKEN",
            message=ERROR_MESSAGES["invalid_token"],
            retry_after_seconds=60,
        )

    # Validate token length (minimum JWT length check)
    if not token or len(token) < 32:
        raise AuthenticationError(
            code="INVALID_TOKEN",
            message="Invalid token format. Token too short.",
            retry_after_seconds=120,
        )

    return token


async def get_optional_current_user_id(
    raw_token: str = Depends(get_oauth2_token),
) -> Optional[int]:
    """Get current user ID from token or None if validation fails.

    Args:
        raw_token: OAuth2 bearer token string (auto-extracted).

    Returns:
        User ID as integer, or None if authentication failed/is missing.

    Example:
        >>> await get_optional_current_user_id(token)  # Returns int | None
    """
    try:
        payload = jwt.decode(
            raw_token,
            settings.secret_key,
            algorithms=[settings.algorithm]
        )

        user_id_str = payload.get("sub")

        if user_id_str:
            return int(user_id_str)
    except JWTError:
        pass
    except ValueError:
        pass

    return None


async def get_required_current_user_id(
    raw_token: str = Depends(get_oauth2_token),
) -> int:
    """Get current user ID from token, required for all endpoints.

    Args:
        raw_token: OAuth2 bearer token string (auto-extracted).

    Returns:
        User ID as integer.

    Raises:
        HTTPException: If token is invalid or expired (401).
    """
    user_id = await get_optional_current_user_id(raw_token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ERROR_MESSAGES["invalid_credentials"]
        )

    return user_id


__all__: list[str] = [
    "oauth2_scheme",
    "AuthenticationError",
    "TokenValidationError",
    "get_oauth2_token",
    "get_optional_current_user_id",
]
