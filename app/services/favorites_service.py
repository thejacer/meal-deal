"""
Favorites service for managing user meal favorites - Database-backed implementation.
"""

from typing import List, Optional

from sqlalchemy import desc
from sqlmodel import Session, select

from app.models.favorite import Favorite
from app.models.meal import Meal


class ValidationError(Exception):
    """Custom validation error."""

    pass


class FavoriteNotFoundError(Exception):
    """Exception raised when a favorite is not found."""

    pass


class FavoritesService:
    """Service class for managing meal favorites with database persistence."""

    def __init__(self, session: Session) -> None:
        """Initialize favorites service with database session.

        Args:
            session: SQLModel database session for queries.
        """
        self.session = session

    def add_favorite(self, user_id: int, meal_id: int) -> Favorite:
        """Add a meal to a user's favorites.

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to favorite.

        Returns:
            The created Favorite object.

        Raises:
            ValidationError: If duplicate entry or invalid IDs.
        """
        # Check for duplicate
        existing = self.session.exec(
            select(Favorite).where(
                Favorite.user_id == user_id,
                Favorite.meal_id == meal_id,
            )
        ).first()

        if existing:
            raise ValidationError("Already favorited")

        # Create new favorite
        favorite = Favorite(user_id=user_id, meal_id=meal_id)

        self.session.add(favorite)
        self.session.commit()
        self.session.refresh(favorite)

        return favorite

    def get_favorites(
        self, user_id: Optional[int] = None, include_meal_details: bool = False
    ) -> List[Favorite]:
        """Get all favorites, optionally filtered by user.

        Args:
            user_id: Optional filter by user ID.
            include_meal_details: If True, eager load meal details.

        Returns:
            List of favorite objects.
        """
        statement = select(Favorite)

        if user_id is not None:
            statement = statement.where(Favorite.user_id == user_id)

        statement = statement.order_by(desc(Favorite.created_at))  # type: ignore
        return list(self.session.exec(statement).all())

    def get_user_favorites_with_meals(
        self, user_id: int
    ) -> List[tuple[Favorite, Meal]]:
        """Get favorites for a specific user with full meal details.

        Args:
            user_id: ID of the user to filter by.

        Returns:
            List of tuples (Favorite, Meal) for that user.
        """
        statement = (
            select(Favorite, Meal)
            .join(Meal)
            .where(Favorite.user_id == user_id)
            .order_by(desc(Favorite.created_at))  # type: ignore
        )
        results = self.session.exec(statement).all()
        return [(fav, meal) for fav, meal in results]

    def get_user_favorites(self, user_id: int) -> List[Favorite]:
        """Get favorites for a specific user.

        Args:
            user_id: ID of the user to filter by.

        Returns:
            List of favorite meals for that user.
        """
        return self.get_favorites(user_id)

    def get_all_favorites(self) -> List[Favorite]:
        """Get all favorites in the system.

        Returns:
            List of all favorite objects.
        """
        return self.get_favorites()

    def remove_favorite(self, user_id: int, meal_id: int) -> bool:
        """Remove a meal from user's favorites.

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to unfavorite.

        Returns:
            True if favorite was removed, False otherwise.
        """
        favorite = self.session.exec(
            select(Favorite).where(
                Favorite.user_id == user_id,
                Favorite.meal_id == meal_id,
            )
        ).first()

        if favorite:
            self.session.delete(favorite)
            self.session.commit()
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
        favorite = self.session.exec(
            select(Favorite).where(
                Favorite.user_id == user_id,
                Favorite.meal_id == meal_id,
            )
        ).first()

        return favorite is not None

    def is_user_favorited_meal(self, user_id: int, meal_id: int) -> bool:
        """Check if a user has favorited a specific meal (alias for better naming).

        Args:
            user_id: ID of the user.
            meal_id: ID of the meal to check.

        Returns:
            True if favorited, False otherwise.
        """
        return self.is_favorited_by_user(user_id, meal_id)

    def get_favorite_by_id(self, favorite_id: int) -> Optional[Favorite]:
        """Get a favorite by its ID.

        Args:
            favorite_id: ID of the favorite record.

        Returns:
            Favorite object or None if not found.
        """
        statement = select(Favorite).where(Favorite.id == favorite_id)
        return self.session.exec(statement).first()


def get_favorites_service(session: Session) -> FavoritesService:
    """Factory function to create a FavoritesService with the given session."""
    return FavoritesService(session)


# For FastAPI dependency injection
def get_favorites_service_dep(session: Session) -> FavoritesService:
    """Dependency for FastAPI to inject FavoritesService."""
    return FavoritesService(session)


__all__ = [
    "FavoritesService",
    "get_favorites_service",
    "get_favorites_service_dep",
    "ValidationError",
    "FavoriteNotFoundError",
]
