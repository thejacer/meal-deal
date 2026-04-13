"""
Favorites management API endpoints.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.favorite import FavoriteCreate, FavoriteResponse, IsFavoritedResponse
from app.services.favorites_service import FavoritesService, ValidationError

router = APIRouter()


def get_favorites_service(session: Session = Depends(get_session)) -> FavoritesService:
    """Dependency to create FavoritesService with database session."""
    return FavoritesService(session)


@router.get("/", tags=["Favorites"], response_model=List[FavoriteResponse])
async def list_all_favorites(
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """List all favorites for the current user."""
    try:
        return service.get_user_favorites(current_user_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get(
    "/user/{user_id}", tags=["Favorites"], response_model=List[FavoriteResponse]
)
async def get_user_favorites(
    user_id: int,
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """Get favorites for a specific user."""
    if user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access these favorites",
        )
    try:
        return service.get_user_favorites(current_user_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.post(
    "/",
    tags=["Favorites"],
    response_model=FavoriteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_favorite(
    request: FavoriteCreate,
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """Add a meal to user's favorites."""
    try:
        result = service.add_favorite(current_user_id, request.meal_id)
        return result
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.delete(
    "/meals/{meal_id}",
    tags=["Favorites"],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_favorite_by_meal(
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """Remove a meal from the current user's favorites (by meal ID only)."""
    try:
        success = service.remove_favorite(current_user_id, meal_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Meal {meal_id} not found in favorites",
            )
        return None
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.delete(
    "/{user_id}/{meal_id}",
    tags=["Favorites"],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_favorite(
    user_id: int,
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """Remove a meal from user's favorites (legacy path with user_id)."""
    if user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this favorite",
        )
    try:
        success = service.remove_favorite(current_user_id, meal_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Meal {meal_id} not found in favorites for user {user_id}",
            )
        return None
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get(
    "/is_favorited/{user_id}/{meal_id}",
    tags=["Favorites"],
    response_model=IsFavoritedResponse,
)
async def is_favorite(
    user_id: int,
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
    service: FavoritesService = Depends(get_favorites_service),
):
    """Check if a meal is favorited by the given user."""
    if user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this favorite",
        )
    try:
        is_favorited = service.is_user_favorited_meal(current_user_id, meal_id)
        return IsFavoritedResponse(
            user_id=user_id,
            meal_id=meal_id,
            is_favorited=is_favorited,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )
