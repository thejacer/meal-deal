"""
Sharing routes.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def get_shared_meals():
    """Get shared meals."""
    return {"shared_meals": []}


@router.post("/share")
async def share_meal():
    """Share a meal."""
    return {"message": "Meal shared"}


@router.delete("/unshare/{share_id}")
async def unshare_meal(share_id: int):
    """Unshare a meal."""
    return {"share_id": share_id, "message": "Meal unshared"}
