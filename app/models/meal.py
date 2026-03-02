"""
Meal model for meal deal application.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class MealBase(SQLModel):
    """Meal base model with common fields."""

    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=500)
    cuisine_type: Optional[str] = None
    meal_type: str = Field(default="lunch", pattern="^(lunch|dinner)$")
    prep_time_minutes: Optional[int] = Field(default=None, ge=0)
    servings: int = Field(default=1, ge=1)


class Meal(MealBase):
    """Meal database model."""

    __tablename__ = "meal"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id", nullable=False)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)
    updated_at: Optional[datetime] = Field(default_factory=get_datetime_utc)

    ingredients: List["Ingredient"] = Field(
        foreign_key="ingredient.meal_id", relationship="back_populates=meal"
    )
    tags: List["MealTag"] = Field(
        foreign_key="mealtag.meal_id", relationship="back_populates=meal"
    )
    user: Optional["User"] = Field(
        foreign_key="user.id", relationship="back_populates=meals"
    )


class MealCreate(SQLModel):
    """Meal creation schema."""

    title: str
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: str = "lunch"
    prep_time_minutes: Optional[int] = None
    servings: int = 1
    ingredients: List["IngredientCreate"] = []


class MealUpdate(SQLModel):
    """Meal update schema."""

    title: Optional[str] = None
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: Optional[str] = None
    prep_time_minutes: Optional[int] = None
    servings: Optional[int] = None


class Ingredient(SQLModel):
    """Ingredient database model."""

    __tablename__ = "ingredient"

    id: Optional[int] = Field(default=None, primary_key=True)
    meal_id: str = Field(foreign_key="meal.id", nullable=False)
    name: str = Field(min_length=1, max_length=255)
    quantity: Optional[str] = None
    unit: Optional[str] = None
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)

    meal: Optional["Meal"] = Field(
        foreign_key="meal.id", relationship="back_populates=ingredients"
    )


class IngredientCreate(SQLModel):
    """Ingredient creation schema."""

    name: str
    quantity: Optional[str] = None
    unit: Optional[str] = None


class MealTag(SQLModel):
    """Meal tag database model."""

    __tablename__ = "mealtag"

    id: Optional[int] = Field(default=None, primary_key=True)
    meal_id: str = Field(foreign_key="meal.id", nullable=False)
    name: str = Field(min_length=1, max_length=100)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)

    meal: Optional["Meal"] = Field(
        foreign_key="meal.id", relationship="back_populates=tags"
    )


class MealTagCreate(SQLModel):
    """Meal tag creation schema."""

    name: str
