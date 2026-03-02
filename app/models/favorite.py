"""
Favorite model for meal deal application.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class Favorite(SQLModel):
    """Favorite database model."""

    __tablename__ = "favorite"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id", nullable=False)
    meal_id: str = Field(foreign_key="meal.id", nullable=False)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)
