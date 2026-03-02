"""
Favorites routes.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def get_favorites():
    """Get all favorites."""
    return {"favorites": []}


@router.post("/")
async def add_favorite():
    """Add a favorite meal."""
    return {"message": "Favorite added"}


@router.delete("/{favorite_id}")
async def remove_favorite(favorite_id: int):
    """Remove a favorite."""
    return {"favorite_id": favorite_id, "message": "Favorite removed"}
