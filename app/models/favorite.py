"""
Favorite model for meal deal application.
"""

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class Favorite(SQLModel, table=True):
    """Favorite relation between user and meal."""

    __tablename__ = "favorite"  # pyright: ignore

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, default=1)
    meal_id: int = Field(foreign_key="meal.id", nullable=False, default=1)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)


class FavoriteCreate(BaseModel):
    """Request model for creating a favorite."""

    meal_id: int


class FavoriteResponse(BaseModel):
    """Response model for a favorite."""

    id: int
    user_id: int
    meal_id: int
    created_at: Optional[datetime] = None


class IsFavoritedResponse(BaseModel):
    """Response model for checking if a meal is favorited."""

    user_id: int
    meal_id: int
    is_favorited: bool
