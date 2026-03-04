"""
Service layer package for meal deal application.

This module contains all business logic services that handle
database operations, validation, and core functionality.
"""

from app.services.base import BaseService
from app.services.favorites_service import FavoritesService
from app.services.meals_service import MealsService
from app.services.sharing_service import SharingService

__all__ = [
    "BaseService",
    "MealsService",
    "FavoritesService",
    "SharingService",
]
