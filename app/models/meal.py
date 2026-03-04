"""
Meal model for meal deal application.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class MealBase(SQLModel):
    """Meal base model with common fields."""

    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=500)
    cuisine_type: Optional[str] = None
    meal_type: str = "lunch"


class Meal(MealBase):
    """Meal database model."""

    __tablename__ = "meal"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, default=1)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)
    updated_at: Optional[datetime] = Field(default_factory=get_datetime_utc)


class MealCreate(SQLModel):
    """Meal creation schema."""

    title: str
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: str = "lunch"


class MealUpdate(SQLModel):
    """Meal update schema."""

    title: Optional[str] = None
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: Optional[str] = None
