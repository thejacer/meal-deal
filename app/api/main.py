"""
Main API router aggregator.
"""

from fastapi import APIRouter

from app.api.routes import ai_meal_planner, auth, favorites, meals, modifiers, sharing

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(meals.router, prefix="/meals", tags=["meals"])
api_router.include_router(favorites.router, prefix="/favorites", tags=["favorites"])
api_router.include_router(modifiers.router, prefix="/modifiers", tags=["modifiers"])
api_router.include_router(sharing.router, prefix="/sharing", tags=["sharing"])
api_router.include_router(ai_meal_planner.router, tags=["AI Meal Planner"])
