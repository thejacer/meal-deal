"""
Share models for meal deal application.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class ShareBase(SQLModel):
    """Share base model with common fields."""

    meal_id: int = Field(default=..., foreign_key="meal.id")
    shared_by_user_id: int = Field(default=..., foreign_key="user.id")
    recipient_user_id: Optional[int] = Field(
        default=None, foreign_key="user.id"
    )  # None means public share
    permission_level: str = "view"


class Share(ShareBase, table=True):
    """Share database model."""

    __tablename__ = "share"  # pyright: ignore

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)


class ShareCreate(SQLModel):
    """Share creation schema."""

    meal_id: int = Field(default=..., foreign_key="meal.id")
    recipient_user_id: Optional[int] = Field(
        default=None, foreign_key="user.id"
    )
    permission_level: str = "view"


class ShareUpdate(SQLModel):
    """Share update schema."""

    permission_level: Optional[str] = None
    recipient_user_id: Optional[int] = None


class ShareResponse(ShareBase):
    """Share response schema."""

    id: int
    created_at: datetime
