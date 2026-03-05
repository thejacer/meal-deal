"""
API dependencies for meal deal application.
"""

from fastapi import HTTPException, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import decode_access_token

http_bearer = HTTPBearer()


async def get_current_user(
    credentials: str = Depends(http_bearer),
) -> int:
    """Get the current authenticated user ID from JWT token.

    Extracts and validates the JWT access token from the Authorization
    header, decodes it to extract the user_id, and returns it for use
    in protected endpoints.

    Args:
        credentials: HTTP authorization credentials containing the Bearer token.

    Returns:
        The authenticated user's ID as an integer.

    Raises:
        HTTPException: If the token is missing, invalid, or expired (401).
    """
    try:
        user_data = decode_access_token(credentials.credentials)
        if user_data is None:
            raise HTTPException(status_code=401, detail="Invalid authentication")
        return user_data["user_id"]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid authentication")
