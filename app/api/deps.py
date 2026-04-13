"""API dependencies for meal deal application authentication."""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import get_settings

settings = get_settings()

# OAuth2 Password Bearer scheme (properly configured per FastAPI v0.114+)
# Deprecation Note: HTTPBearer is deprecated in recent versions; use OAuth2 forms instead
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user(
    credentials: str = Depends(
        OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
    ),
) -> int:
    """Get current authenticated user ID from JWT token.

    Extracts and validates JWT access token from Authorization header,
    decodes it to extract user_id, and returns for protected endpoints.

    Args:
        credentials: OAuth2PasswordBearer credentials containing bearer token.

    Returns:
        The authenticated user's ID as integer.

    Raises:
        HTTPException: Token missing, invalid, expired (401).

    Example:
        @router.get("/protected")
        async def get_protected_data(current_user_id: int = Depends(get_current_user)):
            return {"user_id": current_user_id}
    """
    try:
        from app.core.security import decode_access_token

        payload = None

        # Extract raw token string (strip "Bearer " prefix if present)
        if credentials is not None and isinstance(credentials, str):
            if credentials.startswith("Bearer "):
                token_string = credentials[7:]  # Remove "Bearer " prefix
            else:
                token_string = credentials
        elif credentials is not None and hasattr(credentials, "credentials"):
            # Handle OAuth2Password bearer as credentials object
            token_string = credentials.credentials
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication credentials",
            )

        if not token_string or not isinstance(token_string, str):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication credentials invalid",
            )

        payload = decode_access_token(token_string)

        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )

        # JWT stores user id under the "sub" claim (set in auth.py create_access_token)
        sub = payload.get("sub") or payload.get("user_id")
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )
        user_id: int = int(sub)
        return user_id

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication Error: {str(e)}",
        )


# Alternative with simpler OAuth2 approach using HTTPBearer (deprecated but still works)
async def get_current_user_optional(
    credentials: str = Depends(
        OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=True)
    ),
) -> int:
    """Get current user or raise HTTPException if not authenticated.

    Args:
        credentials: OAuth2 bearer token string from Authorization header.

    Returns:
        User ID as integer.

    Raises:
        HTTPException: Always raises on missing/invalid credentials (auto_error=True).
    """
    return await get_current_user(credentials)


async def get_optional_current_user(
    credentials: str = Depends(
        OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
    ),
) -> int | None:
    """Get current user ID or None if not authenticated.

    Args:
        credentials: OAuth2 bearer token string (auto_error disabled for optional checks).

    Returns:
        User ID as integer, or None if authentication failed/is missing.
    """
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None


def get_token_from_request(
    credentials: str = Depends(
        OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
    ),
) -> int:
    """Get user ID from JWT token (synchronous helper for auth routes).

    Similar to get_current_user but as a synchronous function that can be
    used in dependency injection without async. Extracts and validates
    the access token from the Authorization header.

    Args:
        credentials: OAuth2 bearer token string from Authorization header.

    Returns:
        User ID as integer extracted from token 'sub' claim.

    Raises:
        HTTPException: 401 on missing, invalid, or expired token.

    Example:
        >>> db: Session = Depends(get_session)
        >>> user_id: int = Depends(get_token_from_request)
    """
    from app.core.security import decode_access_token

    # Handle None credentials
    if credentials is None or not isinstance(credentials, str) or not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
        )

    # Strip "Bearer " prefix if present
    token_string = credentials
    if token_string.startswith("Bearer "):
        token_string = token_string[7:]

    payload = decode_access_token(token_string)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )

    sub = payload.get("sub") or payload.get("user_id")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    return int(sub)


__all__: list[str] = [
    "oauth2_scheme",
    "get_current_user",
    "get_current_user_optional",
    "get_optional_current_user",
    "get_token_from_request",
]
