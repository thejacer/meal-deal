"""
Main API router aggregator.
"""

from fastapi import APIRouter

from app.api.routes import auth, favorites, meals, sharing

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(meals.router, prefix="/meals", tags=["meals"])
api_router.include_router(favorites.router, prefix="/favorites", tags=["favorites"])
api_router.include_router(sharing.router, prefix="/sharing", tags=["sharing"])
