"""AI Provider configuration and management models.

This module contains database models for:
- User AI provider configuration (API keys, model preferences)
- Scheduled meal plan generation settings
- AI job/task tracking for async operations
- Meal reroll history for audit and rollback

Note: AIProvider enum is shared from app.core.ai.base to avoid duplication.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import ConfigDict, Field
from sqlmodel import Field as SQLModelField
from sqlmodel import SQLModel

# Import AIProvider from shared location (avoids enum duplication)
from app.core.ai.base import AIProvider


def get_datetime_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


# -----------------------------------------------------------------------------
# User AI Configuration Models
# -----------------------------------------------------------------------------


class UserAIConfigBase(SQLModel):
    """Base model for user AI configuration.

    Contains all fields for configuring which AI provider a user wants to use,
    their API keys, model preferences, and generation parameters.
    """

    preferred_provider: AIProvider = SQLModelField(
        default=AIProvider.OPENAI,
        description="Default AI provider for meal generation",
    )

    # API keys - encrypted in production, one per provider
    openai_api_key: Optional[str] = SQLModelField(
        default=None, max_length=512, description="OpenAI/ChatGPT API key"
    )
    gemini_api_key: Optional[str] = SQLModelField(
        default=None, max_length=512, description="Google Gemini API key"
    )
    openrouter_api_key: Optional[str] = SQLModelField(
        default=None, max_length=512, description="OpenRouter API key"
    )
    llama_cpp_url: str = SQLModelField(
        default="http://localhost:8080",
        max_length=512,
        description="URL for local llama.cpp server",
    )
    llama_cpp_api_key: Optional[str] = SQLModelField(
        default=None, max_length=512, description="API key for local llama.cpp server"
    )
    llama_cpp_use_mcp_search: bool = SQLModelField(
        default=False,
        description="Enable MCP Brave search grounding for LlamaCpp provider",
    )

    # Auto-generation settings
    auto_generation_enabled: bool = SQLModelField(
        default=False,
        description="Enable automatic weekly meal generation every Sunday 07:00 UTC",
    )
    auto_gen_leftovers_count: int = SQLModelField(
        default=2,
        ge=0,
        le=7,
        description="Number of leftover meals per week (auto-gen)",
    )
    auto_gen_favorites_count: int = SQLModelField(
        default=1,
        ge=0,
        le=7,
        description="Number of favorite meals per week (auto-gen)",
    )
    auto_gen_auto_approve: bool = SQLModelField(
        default=True,
        description="Auto-approve generated meals with MCP recipe search",
    )

    # Model selection per provider
    openai_model: str = SQLModelField(
        default="gpt-4o-mini", max_length=128, description="OpenAI model name"
    )
    gemini_model: str = SQLModelField(
        default="gemini-1.5-flash", max_length=128, description="Gemini model name"
    )
    openrouter_model: str = SQLModelField(
        default="google/gemini-2.0-flash-exp:free",
        max_length=256,
        description="OpenRouter model identifier",
    )
    llama_cpp_model: str = SQLModelField(
        default="llama-3.1-8b-instruct",
        max_length=256,
        description="Local LLM model identifier",
    )

    # Global generation parameters that apply across providers
    temperature: float = SQLModelField(
        default=0.7, ge=0.0, le=2.0, description="AI creativity (0-2)"
    )
    max_tokens: int = SQLModelField(
        default=4000,
        ge=-1,
        le=32000,
        description="Maximum tokens in response (-1 = unlimited)",
    )


class UserAIConfig(UserAIConfigBase, table=True):
    """Database model for user AI configuration.

    Each user has exactly one AI configuration that stores their preferred
    provider, API credentials, and generation parameters.
    """

    __tablename__ = "user_ai_config"

    id: Optional[int] = SQLModelField(default=None, primary_key=True)
    user_id: int = SQLModelField(
        foreign_key="user.id", unique=True, nullable=False, index=True
    )


class UserAIConfigCreate(UserAIConfigBase):
    """Schema for creating or updating AI configuration."""

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# AI Jobs Tracking Models
# -----------------------------------------------------------------------------


class AIJobStatus(str, Enum):
    """Status of an async AI generation job."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AITask(SQLModel, table=True):
    """Track async AI meal plan generation tasks.

    This allows tracking the status and results of long-running or
    scheduled AI generation jobs without blocking HTTP requests.
    """

    __tablename__ = "ai_task"

    id: Optional[int] = SQLModelField(default=None, primary_key=True)
    user_id: int = SQLModelField(foreign_key="user.id", nullable=False, index=True)
    task_type: str = SQLModelField(
        default="weekly_plan",
        max_length=50,
        description="Type of AI task (weekly_plan, single_meal, reroll)",
    )
    status: AIJobStatus = SQLModelField(default=AIJobStatus.PENDING)

    # JSON-encoded parameters for the task
    parameters_json: Optional[str] = SQLModelField(
        default=None, max_length=10000, description="JSON encoded task parameters"
    )

    # Result references - populated when completed
    result_week_plan_id: Optional[int] = SQLModelField(
        default=None,
        foreign_key="week_plan.id",
        nullable=True,
        description="Generated week plan ID (if applicable)",
    )
    result_meal_id: Optional[int] = SQLModelField(
        default=None,
        foreign_key="meal.id",
        nullable=True,
        description="Generated meal ID (for single meal tasks)",
    )

    # Error tracking for failed jobs
    error_message: Optional[str] = SQLModelField(
        default=None, max_length=2000, description="Error details if job failed"
    )

    # Full raw LLM response stored for debugging — TEXT column, no length limit
    raw_response: Optional[str] = SQLModelField(
        default=None, description="Raw LLM output for debugging"
    )
    provider_used: Optional[AIProvider] = SQLModelField(
        default=None, description="Which AI provider executed this task"
    )

    # Timestamps
    created_at: Optional[datetime] = SQLModelField(
        default_factory=get_datetime_utc, index=True
    )
    started_at: Optional[datetime] = SQLModelField(
        default=None, description="When job processing began"
    )
    completed_at: Optional[datetime] = SQLModelField(
        default=None, description="When job finished or failed"
    )


class AITaskCreate(SQLModel):
    """Schema for creating an AI task."""

    user_id: int
    task_type: str = "weekly_plan"
    parameters_json: Optional[str] = None


class AITaskResponse(SQLModel):
    """Schema for returning AI task status."""

    id: int
    user_id: int
    task_type: str
    status: AIJobStatus
    parameters_json: Optional[str] = None
    result_week_plan_id: Optional[int] = None
    result_meal_id: Optional[int] = None
    error_message: Optional[str] = None
    raw_response: Optional[str] = None
    provider_used: Optional[AIProvider] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


# -----------------------------------------------------------------------------
# Meal Reroll History Models
# -----------------------------------------------------------------------------


class MealReroll(SQLModel, table=True):
    """Track meal reroll versions for audit and rollback.

    When a user rerolls a meal (generates alternative), this record
    keeps the original meal ID and new meal ID for tracking purposes.
    """

    __tablename__ = "meal_reroll"

    id: Optional[int] = SQLModelField(default=None, primary_key=True)
    original_meal_id: Optional[int] = SQLModelField(
        default=None,
        foreign_key="meal.id",
        nullable=True,
        description="Original meal that was rerolled (may be null if deleted)",
    )
    new_meal_id: int = SQLModelField(
        foreign_key="meal.id", description="New meal generated from reroll"
    )
    week_plan_slot_id: Optional[int] = SQLModelField(
        default=None,
        foreign_key="week_plan_meal.id",
        nullable=True,
        description="Week plan slot that was updated",
    )
    trigger_reason: str = SQLModelField(
        default="user_reroll", max_length=255, description="Why this meal was rerolled"
    )
    created_at: Optional[datetime] = SQLModelField(default_factory=get_datetime_utc)


class MealRerollCreate(SQLModel):
    """Schema for creating a reroll record."""

    original_meal_id: Optional[int] = None
    new_meal_id: int
    week_plan_slot_id: Optional[int] = None
    trigger_reason: str = "user_reroll"


# -----------------------------------------------------------------------------
# Module Exports
# -----------------------------------------------------------------------------

__all__ = [
    # Enums
    "AIProvider",  # Shared from core.ai.base
    "AIJobStatus",
    # User AI Config
    "UserAIConfigBase",
    "UserAIConfig",
    "UserAIConfigCreate",
    # Task Tracking
    "AITask",
    "AITaskCreate",
    "AITaskResponse",
    # Reroll History
    "MealReroll",
    "MealRerollCreate",
]
