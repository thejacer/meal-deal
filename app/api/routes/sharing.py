"""
Sharing API routes for meal deal application.

This module provides REST endpoints for managing meal shares including:
- Creating shares (private to user or public)
- Listing shared meals and incoming shares
- Deleting/unsharing meals
- Updating share permission levels
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models.share import ShareResponse
from app.services.sharing_service import (
    DuplicateShareException,
    InsufficientPermissionsException,
    InvalidPermissionLevel,
    MealNotOwnerException,
    RecipientNotFoundException,
    ShareNotFoundError,
    ShareValidationError,
    share_service,
)

router = APIRouter()


class ShareRequest(BaseModel):
    """Request body for sharing a meal.

    Attributes:
        meal_id: The ID of the meal to share.
        recipient_user_id: User ID to share with (None for public sharing).
        permission_level: Permission level to grant (view/edit/administer).
    """

    meal_id: int = Field(..., description="The ID of the meal to share")
    recipient_user_id: Optional[int] = Field(
        default=None, description="User ID to share with. None for public sharing."
    )
    permission_level: str = Field(
        default="view", description="Permission level: view, edit, or administer"
    )


class PermissionUpdateRequest(BaseModel):
    """Request body for updating share permissions.

    Attributes:
        permission_level: The new permission level to set.
    """

    permission_level: str = Field(..., description="New permission level")


class ShareListResponse(BaseModel):
    """Response containing a list of shares."""

    class Config:
        from_attributes = True

    shares: List[ShareResponse]


class SingleShareResponse(BaseModel):
    """Response containing a single share and message."""

    class Config:
        from_attributes = True

    share: ShareResponse
    message: str


@router.get("/", response_model=ShareListResponse, tags=["sharing"])
async def get_user_shared_meals(
    current_user_id: int = Depends(get_current_user),
) -> ShareListResponse:
    """Get all shares where the current user is involved.

    Retrieves all shares where the authenticated user is either:
    - The sharer (owner of shared meals)
    - A recipient (has been given access to a meal)

    Args:
        current_user_id: ID of the authenticated user from JWT token.

    Returns:
        ShareListResponse containing all relevant shares.

    Raises:
        HTTPException: 401 if not authenticated.
    """
    try:
        shares = share_service.get_user_shares(current_user_id)
        return ShareListResponse(shares=[share.model_dump() for share in shares])
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving shares: {str(e)}",
        ) from None


@router.post(
    "/share",
    response_model=SingleShareResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["sharing"],
)
async def share_meal(
    request: ShareRequest,
    current_user_id: int = Depends(get_current_user),
) -> SingleShareResponse:
    """Create a new share for a meal.

    Shares a meal with another user or publicly (if no recipient specified).
    The authenticated user must own the meal being shared.

    Args:
        request: Request with meal_id, recipient, and permission level.
        current_user_id: ID of authenticated user creating the share.

    Returns:
        SingleShareResponse with the created share and success message.

    Raises:
        HTTPException:
            - 401 if not authenticated
            - 400 if permission level is invalid
            - 403 if user doesn't own the meal
            - 404 if meal or recipient user doesn't exist
            - 409 if share already exists
    """
    try:
        new_share = share_service.create_share(
            meal_id=request.meal_id,
            shared_by_user_id=current_user_id,
            recipient_user_id=request.recipient_user_id,
            permission_level=request.permission_level,
        )
        return SingleShareResponse(
            share=new_share.model_dump(),
            message="Meal shared successfully",
        )
    except InvalidPermissionLevel as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None
    except MealNotOwnerException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None
    except RecipientNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from None
    except DuplicateShareException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from None
    except ShareValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None


@router.delete(
    "/unshare/{share_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["sharing"]
)
async def unshare_meal(
    share_id: int,
    current_user_id: int = Depends(get_current_user),
) -> None:
    """Delete an existing share.

    Removes a share record, revoking access for the recipient.
    Only the meal owner (who created the share) can unshare.

    Args:
        share_id: The ID of the share to delete.
        current_user_id: ID of the authenticated user deleting the share.

    Raises:
        HTTPException:
            - 401 if not authenticated
            - 403 if user cannot delete this share
            - 404 if share doesn't exist
    """
    try:
        share_service.delete_share(share_id, current_user_id)
    except ShareNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from None
    except InsufficientPermissionsException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None


@router.get("/meal/{meal_id}", response_model=ShareListResponse, tags=["sharing"])
async def get_meal_shares(
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
) -> ShareListResponse:
    """Get all shares for a specific meal.

    Returns share records for the specified meal. Only accessible if:
    - The user owns the meal (sees all shares)
    - The user is a recipient of one of the shares

    Args:
        meal_id: The ID of the meal to get shares for.
        current_user_id: ID of the authenticated user.

    Returns:
        ShareListResponse containing all relevant share records for this meal.

    Raises:
        HTTPException: 401 if not authenticated.
    """
    try:
        shares = share_service.get_meal_shares(meal_id, current_user_id)
        return ShareListResponse(shares=[share.model_dump() for share in shares])
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving meal shares: {str(e)}",
        ) from None


@router.put(
    "/{share_id}/permission", response_model=SingleShareResponse, tags=["sharing"]
)
async def update_share_permission(
    share_id: int,
    request: PermissionUpdateRequest,
    current_user_id: int = Depends(get_current_user),
) -> SingleShareResponse:
    """Update the permission level of an existing share.

    Modifies the permission level granted by a share. Only the sharer
    (meal owner who created the share) can update permissions.

    Args:
        share_id: The ID of the share to update.
        request: PermissionUpdateRequest containing the new permission_level.
        current_user_id: ID of the authenticated user making the update.

    Returns:
        SingleShareResponse with the updated share and success message.

    Raises:
        HTTPException:
            - 401 if not authenticated
            - 400 if permission level is invalid
            - 403 if user cannot update this share
            - 404 if share doesn't exist
    """
    try:
        updated_share = share_service.update_permission(
            share_id=share_id,
            user_id=current_user_id,
            new_permission_level=request.permission_level,
        )
        return SingleShareResponse(
            share=updated_share.model_dump(),
            message="Permission level updated successfully",
        )
    except ShareNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from None
    except InvalidPermissionLevel as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None
    except InsufficientPermissionsException as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None
