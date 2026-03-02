"""
User model for meal deal application.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class UserBase(SQLModel):
    """User base model with common fields."""

    email: str = Field(unique=True, index=True, max_length=255)
    hashed_password: str
    is_active: bool = True
    is_superuser: bool = False


class User(UserBase):
    """User database model."""

    __tablename__ = "user"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)
    updated_at: Optional[datetime] = Field(default_factory=get_datetime_utc)

    meals: List["Meal"] = Field(
        foreign_key="meal.user_id", relationship="back_populates=user"
    )
    favorites: List["Favorite"] = Field(
        foreign_key="favorite.user_id", relationship="back_populates=user"
    )


class UserCreate(UserBase):
    """User creation schema."""

    password: str
