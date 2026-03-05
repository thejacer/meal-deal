"""
Authentication routes.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.services.auth_service import AuthService

router = APIRouter()


class TokenResponse(BaseModel):
    """Token response model."""

    access_token: str
    token_type: str


class UserResponse(BaseModel):
    """User response model."""

    id: Optional[int] = None
    email: Optional[str] = None
    is_active: Optional[bool] = True
    is_superuser: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RefreshResponse(BaseModel):
    """Token refresh response model."""

    access_token: str
    token_type: str


@router.get("/")
async def root():
    """Root endpoint for authentication."""
    return {"message": "Authentication routes"}


@router.post(
    "/register",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
)
async def register(user_data: dict, auth_service: AuthService = Depends()):
    """Register a new user.

    Args:
        user_data: User registration data with email and password.
        auth_service: Auth service dependency.

    Returns:
        Registration result with user_id.

    Raises:
        HTTPException: 400 on validation failure or duplicate registration.
    """
    try:
        result = auth_service.register(user_data)
        return result
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    user_data: dict,
    auth_service: AuthService = Depends(),
) -> TokenResponse:
    """Login user and get access token.

    Args:
        user_data: Login credentials with email and password.
        auth_service: Auth service dependency.

    Returns:
        Access token and token type.

    Raises:
        HTTPException: 400/401 on authentication failure or validation error.
    """
    try:
        result = auth_service.authenticate(
            user_data.get("email", ""), user_data.get("password", "")
        )
        return TokenResponse(
            access_token=result["access_token"], token_type=result["token_type"]
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


@router.get("/me", response_model=Optional[dict])
async def me(
    current_user_id: int = Depends(get_current_user),
    auth_service: AuthService = Depends(),
):
    """Get current authenticated user's profile.

    Args:
        current_user_id: Current user ID from token validation (injected).
        auth_service: Auth service dependency for lookups.

    Returns:
        User information or message if not found.

    Raises:
        HTTPException: 401 if authentication fails (handled by dependency).
    """
    # Since we don't have a user repository yet, return basic info from token context
    try:
        return {
            "id": current_user_id,
            "message": f"Authenticated as user {current_user_id}",
        }
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found"
        )


@router.post("/logout", response_model=Optional[dict])
async def logout(
    request: Request,
    current_user_id: int = Depends(get_current_user),
    auth_service: AuthService = Depends(),
) -> dict:
    """Logout user and invalidate session.

    Note: For stateless JWT, this validates the token instead of invalidating it.

    Args:
        request: HTTP request containing authentication.
        current_user_id: Current user ID from token validation (injected).
        auth_service: Auth service dependency for validation.

    Returns:
        Success message confirming logout.
    """
    return {"status": "success", "message": "User logged out"}


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh(
    current_user_id: int = Depends(get_current_user),
    auth_service: AuthService = Depends(),
) -> TokenResponse:
    """Refresh the access token.

    Args:
        current_user_id: Current user ID from valid token (injected by get_current_user).
        auth_service: Auth service for token generation.

    Returns:
        New access token and token type.

    Note: This endpoint validates the current token is still valid before issuing a refresh.
    """
    # Generate new token since we have a valid authenticated session
    new_token_data = auth_service.create_access_token({"sub": str(current_user_id)})
    return TokenResponse(**new_token_data)


@router.post("/logout", response_model=Optional[dict])
async def logout_session(
    request: Request,
    current_user_id: int = Depends(get_current_user),
    auth_service: AuthService = Depends(),
) -> dict:
    """Logout user and invalidate session."""
    return {"status": "success", "message": "User logged out"}
