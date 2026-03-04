"""
Favorites service for managing user meal favorites.
"""

from typing import List, Optional


class ValidationError(Exception):
    """Custom validation error."""

    pass


class FavoritesService:
    """Service class for managing meal favorites."""

    def __init__(self) -> None:
        """Initialize favorites service with empty storage."""
        self._favorites: List[dict] = []

    def add_favorite(self, user_id: int, meal_id: int) -> dict:
        """Add a meal to a user's favorites.

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to favorite.

        Returns:
            Dictionary with success status and data.

        Raises:
            ValidationError: If duplicate entry or invalid IDs.
        """
        # Check for duplicate
        for fav in self._favorites:
            if fav["user_id"] == user_id and fav["meal_id"] == meal_id:
                raise ValidationError("Already favorited")

        # Create new favorite (in production, use timestamp)
        favorite = {
            "id": len(self._favorites) + 1,
            "user_id": user_id,
            "meal_id": meal_id,
        }

        self._favorites.append(favorite)
        return {"data": favorite}

    def get_favorites(self, user_id: Optional[int] = None) -> List[dict]:
        """Get all favorites, optionally filtered by user.

        Args:
            user_id: Optional filter by user ID.

        Returns:
            List of favorite meal objects.
        """
        if user_id is not None:
            return [f for f in self._favorites if f["user_id"] == user_id]

        return self._favorites.copy()

    def get_user_favorites(self, user_id: int) -> List[dict]:
        """Get favorites for a specific user.

        Args:
            user_id: ID of the user to filter by.

        Returns:
            List of favorite meals for that user.
        """
        return self.get_favorites(user_id)

    def get_all_favorites(self) -> List[dict]:
        """Get all favorites in the system.

        Returns:
            List of all favorite meal objects.
        """
        return self._favorites.copy()

    def remove_favorite(self, user_id: int, meal_id: int) -> bool:
        """Remove a meal from user's favorites.

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to unfavorite.

        Returns:
            True if favorite was removed, False otherwise.
        """
        for i, fav in enumerate(self._favorites):
            if fav["user_id"] == user_id and fav["meal_id"] == meal_id:
                self._favorites.pop(i)
                return True

        return False

    def is_favorited_by_user(self, user_id: int, meal_id: int) -> bool:
        """Check if a user has favorited a specific meal.

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to check.

        Returns:
            True if favorited, False otherwise.
        """
        for fav in self._favorites:
            if fav["user_id"] == user_id and fav["meal_id"] == meal_id:
                return True
        return False

    def is_user_favorited_meal(self, user_id: int, meal_id: int) -> bool:
        """Check if a user has favorited a specific meal (alias for better naming).

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to check.

        Returns:
            True if favorited, False otherwise.
        """
        return self.is_favorited_by_user(user_id, meal_id)
