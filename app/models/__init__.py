"""
Models package for meal deal application.
"""

from app.models.favorite import Favorite
from app.models.meal import (
    Meal,
    MealCreate,
)
from app.models.share import Share, ShareCreate, ShareResponse, ShareUpdate
from app.models.user import User, UserCreate

__all__ = [
    "User",
    "UserCreate",
    "Meal",
    "MealCreate",
    "Favorite",
    "Share",
    "ShareCreate",
    "ShareUpdate",
    "ShareResponse",
]
