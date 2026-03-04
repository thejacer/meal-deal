"""
Meal management API endpoints.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.services.meals_service import MealsService, MealNotFoundError
from app.models.meal import MealCreate as MealCreateModel


router = APIRouter()


class CreateMealRequest(BaseModel):
    """Request model for creating a meal."""

    title: str
    description: Optional[str] = None
    cuisine_type: Optional[str] = "none"
    meal_type: Optional[str] = "lunch"


class UpdateMealRequest(BaseModel):
    """Request model for updating a meal."""

    title: Optional[str] = None
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: Optional[str] = None
    prep_time_minutes: Optional[int] = None
    servings: Optional[int] = None


@router.get("/meals")
async def list_meals(service: MealsService = Depends(MealsService)) -> List[dict]:
    """Get all meals."""
    return service.get_all_meals()


@router.get("/meals/by-user/{user_id}")
async def get_user_meals(
    user_id: int, service: MealsService = Depends(MealsService)
) -> List[dict]:
    """Get meals for a specific user."""
    return service.get_meals_by_user(user_id)


@router.get("/meals/{meal_id}")
async def get_meal(meal_id: int, service: MealsService = Depends(MealsService)) -> dict:
    """Get a single meal by ID."""

    try:
        result = service.get_meal_by_id(meal_id)
        return result["data"] if result else {"error": "Meal not found"}
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/meals/{meal_id}")
async def update_meal(
    meal_id: int,
    request: Optional[UpdateMealRequest] = None,
    service: MealsService = Depends(MealsService),
) -> dict:
    """Update an existing meal."""

    if not request:
        raise HTTPException(status_code=400, detail="No data provided for update")

    # Build updates dict with only non-None values
    updates = {
        "title": request.title,
        "description": request.description,
        "cuisine_type": request.cuisine_type,
        "meal_type": request.meal_type,
    }

    try:
        result = service.update_meal(meal_id=meal_id, **updates)
        return result["data"] if result else {"error": "Update failed"}
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/meals")
async def create_meal(
    request: CreateMealRequest, service: MealsService = Depends(MealsService)
) -> dict:
    """Create a new meal."""

    try:
        result = service.create_meal(request.model_dump())
        if not result:
            raise HTTPException(status_code=400, detail="Creation failed")
        return result["data"] if result else {"error": "Creation failed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/meals/{meal_id}")
async def delete_meal(
    meal_id: int, service: MealsService = Depends(MealsService)
) -> dict:
    """Delete a meal by ID."""

    try:
        service.delete_meal(meal_id=meal_id)
        return {"message": "Meal deleted successfully"}
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
