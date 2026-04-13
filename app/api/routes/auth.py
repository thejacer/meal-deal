"""
Authentication routes with refresh token support.
"""

from datetime import datetime
from typing import Generator, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel as PydanticBaseModel
from sqlmodel import Session
from sqlmodel import select as db_select

from app.api.deps import get_token_from_request
from app.api.schemas.auth import (
    LoginRequest,
    LogoutResponse,
    RefreshTokenRequest,
    RefreshTokenResponse,
    RegisterRequest,
    RegisterResponse,
    TokenPairResponse,
)
from app.core.db import SessionLocal, get_session
from app.core.security import create_access_token
from app.models.user import User
from app.services.token_service import TokenService

# Keep local UserResponse defined within routes file to avoid circular imports


router = APIRouter()


@router.get("/")
async def root():
    """Root endpoint for authentication.

    Returns:
        Welcome message indicating available endpoints.
    """
    return {"message": "Authentication routes"}


def get_session() -> Generator[Session, None, None]:
    """Get a database session as a FastAPI dependency.

    Yields:
        Database session for use in endpoint functions.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(user_data: RegisterRequest, db: Session = Depends(get_session)):
    """Register a new user.

    Creates a new user account with email and password validation.
    Password is hashed before storage using bcrypt.

    Args:
        user_data: User registration data with email and password.
        db: Database session for user creation.

    Returns:
        Registration result with created user_id.

    Raises:
        HTTPException: 400 on validation failure or duplicate email.
        HTTPException: 500 on database errors.

    Example:
        >>> POST /api/auth/register
        >>> { "email": "user@example.com", "password": "SecureP@ss123" }
    """
    from sqlmodel import select as db_select

    from app.core.security import get_password_hash
    from app.models.user import User

    db_user = db.exec(db_select(User).where(User.email == user_data.email)).first()

    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered"
        )

    # Create and persist the user
    new_user = User(
        email=user_data.email.lower().strip(),
        hashed_password=get_password_hash(user_data.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    assert new_user.id is not None, "User ID must be set after DB commit"
    return RegisterResponse(user_id=new_user.id, message="User registered successfully")


@router.post(
    "/login",
    response_model=TokenPairResponse,
    status_code=status.HTTP_200_OK,
)
async def login(user_data: LoginRequest, db: Session = Depends(get_session)):
    """Login user and get token pair (access + refresh).

    Authenticates user with email/password and returns both access token
    (short-lived, 30 min) and refresh token (long-lived, 7 days).

    Args:
        user_data: Login credentials with email and password.
        db: Database session for token service creation.

    Returns:
        Token pair response with both tokens and expiry info.

    Raises:
        HTTPException: 401 on invalid credentials.
        HTTPException: 500 on token generation errors.

    Example:
        >>> POST /api/auth/login
        >>> { "email": "user@example.com", "password": "SecureP@ss123" }
        >>> Response:
        >>> {
        >>>   "access_token": "eyJhbG...",
        >>>   "refresh_token": "eyJhbG...",
        >>>   "token_type": "bearer",
        >>>   "expires_in": 1800
        >>> }
    """
    from sqlmodel import select as db_select

    from app.core.security import verify_password
    from app.models.user import User

    # Look up user in DB
    db_user = db.exec(
        db_select(User).where(User.email == user_data.email.lower().strip())
    ).first()

    if not db_user or not verify_password(user_data.password, db_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if not db_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive",
        )

    # Generate access token (db_user.id is always set after commit)
    assert db_user.id is not None, "User ID must be set after DB commit"
    token_data = create_access_token({"sub": str(db_user.id)})

    # Generate corresponding refresh token
    token_service = TokenService(db)
    refresh_token, _ = token_service.create_refresh_token(db_user.id)

    return TokenPairResponse(
        access_token=token_data["access_token"],
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=30 * 60,  # 30 minutes in seconds
    )


@router.get("/me", response_model=dict)
async def me(
    current_user_id: int = Depends(get_token_from_request),
    db: Session = Depends(get_session),
):
    """Get current authenticated user's profile.

    Args:
        current_user_id: Current user ID from token validation (injected).
        db: Database session.

    Returns:
        User information including id and email.

    Raises:
        HTTPException: 401 if authentication fails, 404 if user not found.
    """
    db_user = db.exec(db_select(User).where(User.id == current_user_id)).first()
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return {
        "id": db_user.id,
        "email": db_user.email,
        "is_active": db_user.is_active,
    }


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    refresh_request: RefreshTokenRequest,
    db: Session = Depends(get_session),
):
    """Logout user and invalidate refresh token.

    Accepts the refresh token to be invalidated, preventing further
    use of that specific session. Use this when client explicitly logs out.

    Args:
        refresh_request: Request containing the refresh token to revoke.
        db: Database session for token invalidation.

    Returns:
        Success confirmation message.

    Raises:
        HTTPException: 401 if refresh token is invalid/not found.

    Example:
        >>> POST /api/auth/logout
        >>> { "refresh_token": "eyJhbGc..." }
        >>> Response:
        >>> { "status": "success", "message": "Logged out successfully" }
    """
    from app.services.token_service import TokenService

    token_service = TokenService(db)

    # Revoke the specific refresh token
    revoke_success = token_service.revoke_refresh_token(refresh_request.refresh_token)

    if not revoke_success:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or already revoked refresh token",
        )

    return LogoutResponse(status="success", message="Logged out successfully")


@router.post(
    "/refresh",
    response_model=RefreshTokenResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh(
    refresh_request: RefreshTokenRequest, db: Session = Depends(get_session)
):
    """Refresh the access token using a valid refresh token.

    Exchanges a valid refresh token for new access and refresh tokens.
    This endpoint does NOT require a valid access token - it only needs
    the refresh token in the request body.

    Implements token rotation: the old refresh token is invalidated when
    used, and a new one is issued to limit attack windows.

    Args:
        refresh_request: Request containing the refresh token to use.
        db: Database session for validation and rotation.

    Returns:
        New token pair (access + refresh) after successful refresh.

    Raises:
        HTTPException: 401 on invalid/expired/revoked refresh token.
        HTTPException: 500 on service errors.

    Example:
        >>> POST /api/auth/refresh
        >>> { "refresh_token": "eyJhbG..." }
        >>> Response:
        >>> {
        >>>   "access_token": "new_eyJ...",
        >>>   "refresh_token": "new_refresh_eyJ...",
        >>>   "token_type": "bearer",
        >>>   "expires_in": 1800
        >>> }
    """
    token_service = TokenService(db)

    # Validate the refresh token first
    validation_result = token_service.validate_refresh_token(
        refresh_request.refresh_token
    )

    if not validation_result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user_id = validation_result["user_id"]

    # Rotate the refresh token (revoke old, issue new)
    try:
        new_refresh_token, _ = token_service.rotate_refresh_token(
            refresh_request.refresh_token
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token rotation failed: {str(e)}",
        )

    # Generate new access token
    new_access_data = create_access_token({"sub": str(user_id)})

    return RefreshTokenResponse(
        access_token=new_access_data["access_token"],
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=30 * 60,
    )


@router.post("/logout-all", response_model=LogoutResponse)
async def logout_all(
    user_id: int = Depends(get_token_from_request),
    db: Session = Depends(get_session),
):
    """Revoke all refresh tokens for current user.

    Invalidates ALL active refresh tokens for the user's account.
    Useful when:
    - User suspects account compromise
    - User changed password and wants to lock out other sessions
    - Manual "logout from all devices" request

    Args:
        user_id: Current authenticated user ID.
        db: Database session for bulk token invalidation.

    Returns:
        Success message with count of invalidated tokens (in detail).
    """
    token_service = TokenService(db)

    # Invalidate all tokens for this user
    count = token_service.invalidate_all_user_tokens(user_id)

    return LogoutResponse(
        status="success",
        message=f"Logged out from all {count} active sessions",
    )


@router.get("/tokens/active")
async def list_active_tokens(
    user_id: int = Depends(get_token_from_request),
    db: Session = Depends(get_session),
):
    """List all active (non-revoked) refresh tokens for current user.

    Useful for implementing "active sessions" UI where users can see
    their authenticated devices/sessions and revoke specific ones.

    Args:
        user_id: Current authenticated user ID.
        db: Database session for token lookup.

    Returns:
        List of active refresh tokens with metadata (excluding the actual token).

    Example:
        >>> GET /api/auth/tokens/active
        >>> { "tokens": [
        >>>     {"id": 1, "created_at": "2026-01-01T10:00:00", "expires_at": "..."},
        >>>     ...
        >>> ] }
    """

    # Use top-level import and make fields optional for safety
    class ActiveTokenSummary(PydanticBaseModel):
        """Schema for summarizing token info without exposing sensitive data."""

        id: Optional[int] = None
        created_at: Optional[datetime] = None
        expires_at: Optional[datetime] = None

    token_service = TokenService(db)

    active_tokens = token_service.get_user_tokens(user_id, revoked_only=False)

    # Return only safe metadata (NOT the actual tokens)
    return {
        "tokens": [
            ActiveTokenSummary(
                id=t.id,
                created_at=t.created_at,
                expires_at=t.expires_at,
            ).model_dump()
            for t in active_tokens
        ],
        "count": len(active_tokens),
    }


__all__: list[str] = [
    "router",
    "root",
    "register",
    "login",
    "me",
    "logout",
    "refresh",
    "logout_all",
    "list_active_tokens",
]
