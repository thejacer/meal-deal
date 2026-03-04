"""
Meals service for managing meals and ingredients.
"""

from typing import List, Optional


class ValidationError(Exception):
    """Custom validation error for service layer."""

    pass


class MealNotFoundError(ValidationError):
    """Exception raised when meal is not found."""

    def __init__(self, meal_id: int) -> None:
        self.meal_id = meal_id
        super().__init__(f"Meal {meal_id} not found")


class InvalidMealTypeException(Exception):
    """Exception raised for invalid meal type."""

    pass


class MealsService:
    """Service class for managing meals."""

    def __init__(self) -> None:
        """Initialize meals service with empty storage."""
        self._meals: List[dict] = []
        self._next_id = 1

    def create_meal(
        self,
        user_id: int,
        title: str,
        description: Optional[str] = None,
        cuisine_type: Optional[str] = "none",
        meal_type: str = "lunch",
        **kwargs,
    ) -> dict:
        """Create a new meal.

        Args:
            user_id: ID of the user creating the meal.
            title: Meal title (required).
            description: Optional meal description.
            cuisine_type: Optional cuisine type.
            meal_type: Type of meal (lunch/dinndr - default: lunch).
            **kwargs: Additional properties like prep_time_minutes, servings.

        Returns:
            Dictionary with success status and meal data.

        Raises:
            ValidationError: If title is empty or invalid parameters provided.
            InvalidMealTypeException: If meal_type is not valid.
        """
        if not title or len(title.strip()) == 0:
            raise ValidationError("Title is required and cannot be empty")

        if meal_type not in ["lunch", "dinner"]:
            raise InvalidMealTypeException("meal_type must be 'lunch' or 'dinner'")

        meal = {
            "id": self._next_id,
            "user_id": user_id,
            "title": title,
            "description": description,
            "cuisine_type": cuisine_type,
            "meal_type": meal_type,
            **kwargs,
        }

        self._meals.append(meal)
        self._next_id += 1

        return {"success": True, "data": meal}

    def get_meal_by_id(self, meal_id: int) -> dict:
        """Get a single meal by ID.

        Args:
            meal_id: Meal ID to retrieve.

        Returns:
            Dictionary with success status and meal data or error.
        """
        for meal in self._meals:
            if meal["id"] == meal_id:
                return {"success": True, "data": meal}

        raise MealNotFoundError(meal_id)

    def get_meals_by_user(self, user_id: int) -> List[dict]:
        """Get all meals for a specific user.

        Args:
            user_id: ID of the user to filter by.

        Returns:
            List of meal dictionaries for that user.
        """
        return [meal for meal in self._meals if meal["user_id"] == user_id]

    def update_meal(self, meal_id: int, **updates) -> dict:
        """Update a meal by ID.

        Args:
            meal_id: ID of the meal to update.
            **updates: Key-value pairs for fields to update.

        Returns:
            Dictionary with success status and updated meal data.

        Raises:
            MealNotFoundError: If meal not found.
        """
        for i, meal in enumerate(self._meals):
            if meal["id"] == meal_id:
                # Remove any fields we shouldn't update (like id, created_at)
                self._meals[i].update(
                    {k: v for k, v in updates.items() if k not in ["id", "created_at"]}
                )
                return {"success": True, "data": self._meals[i]}

        raise MealNotFoundError(meal_id)

    def delete_meal(self, meal_id: int) -> dict:
        """Delete a meal by ID.

        Args:
            meal_id: ID of the meal to delete.

        Returns:
            Dictionary with success status and deleted meal data.

        Raises:
            MealNotFoundError: If meal not found.
        """
        for i, meal in enumerate(self._meals):
            if meal["id"] == meal_id:
                removed = self._meals.pop(i)
                return {"success": True, "data": removed}

        raise MealNotFoundError(meal_id)

    def get_all_meals(self) -> List[dict]:
        """Get all meals in the system.

        Returns:
            List of all meal dictionaries.
        """
        return self._meals.copy()
