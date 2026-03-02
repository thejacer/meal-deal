"""
Meal routes.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def get_meals():
    """Get all meals."""
    return {"meals": []}


@router.post("/")
async def create_meal():
    """Create a new meal."""
    return {"message": "Meal created"}


@router.get("/{meal_id}")
async def get_meal(meal_id: int):
    """Get a specific meal."""
    return {"meal_id": meal_id, "meal": {}}


@router.put("/{meal_id}")
async def update_meal(meal_id: int):
    """Update a meal."""
    return {"meal_id": meal_id, "message": "Meal updated"}


@router.delete("/{meal_id}")
async def delete_meal(meal_id: int):
    """Delete a meal."""
    return {"meal_id": meal_id, "message": "Meal deleted"}
