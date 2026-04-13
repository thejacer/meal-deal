"""JWT authentication middleware for OAuth2 token handling."""

from typing import Optional

from fastapi import HTTPException, Request, status


async def verify_jwt_token(request: Request) -> Optional[dict]:
    """Verify JWT token from Authorization header.
    
    Extracts bearer token, validates format, and returns decoded payload or None if invalid.
    
    Args:
        request: FastAPI HTTP request containing authentication details.
    
    Returns:
        Decoded JWT payload as dict, or None if no valid token present.
        
    Raises:
        Never raises HTTPException (returns None on failure).
    """
    auth_header = request.headers.get("Authorization")

    if not auth_header or not auth_header.startswith("Bearer "):
        return None

    token = auth_header[7:]  # Remove "Bearer " prefix

    if not token:
        return None

    try:
        from jose import jwt as jose_jwt

        payload = jose_jwt.decode(
            token,
            settings.secret_key,  # Replace with settings.secret_key in production
            algorithms=["HS256"]
        )

        return {
            "token": token,
            "payload": payload,
            "valid": True
        }

    except Exception as e:
        return {
            "token": token[:10] + "...",  # Mask sensitive data
            "error": str(e),
            "valid": False
        }


class JWTAuthMiddleware:
    """JWT authentication middleware class for production use."""

    def __init__(self, app):
        """Initialize with FastAPI application instance."""
        self.app = app

    async def __call__(self, request, call_next):
        """Process requests with JWT validation."""
        token_info = await verify_jwt_token(request)

        if not token_info or not token_info.get("valid"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )

        request.state.user_id = token_info["payload"].get("user_id")
        response = await call_next(request)

        return response


__all__: list[str] = [
    "verify_jwt_token",
    "JWTAuthMiddleware"
]
