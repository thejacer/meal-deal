"""
Models package for meal deal application.
"""

from app.models.favorite import Favorite
from app.models.meal import (
    Ingredient,
    IngredientCreate,
    Meal,
    MealCreate,
    MealTag,
    MealTagCreate,
)
from app.models.user import User, UserCreate

__all__ = [
    "User",
    "UserCreate",
    "Meal",
    "MealCreate",
    "Ingredient",
    "IngredientCreate",
    "MealTag",
    "MealTagCreate",
    "Favorite",
]
