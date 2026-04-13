"""
Plan Modifier model for AI meal planning.

Modifiers are free-text natural language instructions (badges) that users
can create, save, and apply to their AI meal plans. They are injected
raw into the LLM generation prompt.

Examples:
- "no meat on Fridays"
- "gluten free"
- "my kids hate mushrooms"
- "budget under £5 per meal"
"""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


class PlanModifierBase(SQLModel):
    """Base modifier model with common fields."""

    text: str = Field(
        min_length=1,
        max_length=255,
        description="Natural language modifier text (e.g., 'no meat on Fridays')",
    )
    color: str = Field(
        default="#ec4899",  # pink-500
        max_length=7,
        description="Hex color code for badge display",
    )


class PlanModifier(PlanModifierBase, table=True):
    """Database model for user-created plan modifiers.

    Each modifier is scoped to a single user and can be reused across
    multiple meal plan generations.
    """

    __tablename__ = "plan_modifier"  # pyright: ignore

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(
        foreign_key="user.id",
        nullable=False,
        description="Owner of this modifier badge",
    )
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)


class PlanModifierCreate(SQLModel):
    """Schema for creating a new modifier."""

    text: str
    color: Optional[str] = "#ec4899"


class PlanModifierUpdate(SQLModel):
    """Schema for updating a modifier (partial updates)."""

    text: Optional[str] = None
    color: Optional[str] = None


__all__ = [
    "PlanModifier",
    "PlanModifierBase",
    "PlanModifierCreate",
    "PlanModifierUpdate",
]
