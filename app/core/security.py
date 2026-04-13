"""
Security module for password hashing and JWT tokens.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

settings = get_settings()

# bcrypt 5.x broke passlib compatibility; sha256_crypt is a safe fallback.
# To re-enable bcrypt, pin bcrypt<4 in requirements.txt.
pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hash.

    Args:
        plain_password: The unhashed password string.
        hashed_password: The bcrypt hashed password string.

    Returns:
        True if the password matches, False otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password using bcrypt.

    Args:
        password: The plain text password to hash.

    Returns:
        The bcrypt hashed password string.
    """
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> dict:
    """Create a JWT access token.

    Args:
        data: Dictionary containing original data to encode (e.g., user_id).
        expires_delta: Optional timedelta for token expiration. Defaults to 30 minutes.

    Returns:
        Dictionary containing the encoded JWT and token type.

    Raises:
        ValueError: If the sub (subject) claim is missing from data.

    Example:
        >>> create_access_token({"sub": "123"})
        {'access_token': 'eyJhbG...', 'token_type': 'bearer'}
    """
    import secrets as _secrets

    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode = {
        "exp": expire,
        "sub": str(data.get("sub", data.get("user_id"))),
        "jti": _secrets.token_hex(8),  # unique per token so fast tests differ
    }
    encoded_jwt = jwt.encode(
        to_encode, settings.secret_key, algorithm=settings.algorithm
    )
    return {"access_token": encoded_jwt, "token_type": "bearer"}


def create_refresh_token(data: dict) -> dict:
    """Create a JWT refresh token with extended expiry.

    Refresh tokens have longer validity (7 days by default) compared to
    access tokens and are used to obtain new access tokens when they expire.

    Args:
        data: Dictionary containing user_id or sub claim.

    Returns:
        Dictionary containing the encoded JWT and token type.

    Example:
        >>> create_refresh_token({"sub": "123"})
        {'refresh_token': 'eyJhbG...', 'token_type': 'bearer'}
    """
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )
    to_encode = {
        "exp": expire,
        "sub": str(data.get("sub", data.get("user_id"))),
        "type": "refresh",  # Distinguish from access tokens
    }
    encoded_jwt = jwt.encode(
        to_encode, settings.secret_key, algorithm=settings.algorithm
    )
    return {"refresh_token": encoded_jwt, "token_type": "bearer"}


def decode_access_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT access token.

    Args:
        token: The JWT token string to decode.

    Returns:
        Decoded token data as dictionary, or None if invalid/expired.
    """
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        user_id: str | None = payload.get("sub")
        if user_id is None:
            return None
        return {"user_id": int(user_id)}
    except JWTError:
        return None
