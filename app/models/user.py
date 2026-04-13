"""
User model for meal deal application.
"""

import re
from datetime import datetime, timezone
from typing import Optional

from pydantic import field_validator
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


class User(UserBase, table=True):
    """User database model."""

    __tablename__ = "user"  # pyright: ignore

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: Optional[datetime] = Field(default_factory=get_datetime_utc)
    updated_at: Optional[datetime] = Field(default_factory=get_datetime_utc)


class UserCreate(SQLModel):
    """User creation schema for registration."""

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        if not v or len(v) > 255:
            raise ValueError("Email must be between 1 and 255 characters")

        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        if not re.match(email_pattern, v):
            raise ValueError("Invalid email format")

        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")

        has_uppercase = any(c.isupper() for c in v)
        has_lowercase = any(c.islower() for c in v)
        has_digit = any(c.isdigit() for c in v)
        has_special = any(c in '!@#$%^&*(),.?":{}|<>' for c in v)

        if not all([has_uppercase, has_lowercase, has_digit]):
            raise ValueError(
                "Password must contain uppercase, lowercase letters and at least one number"
            )

        return v


class UserUpdate(SQLModel):
    """User update schema for partial updates."""

    email: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
