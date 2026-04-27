"""AI Meal Planner API schemas for request/response validation."""

from datetime import datetime
from enum import Enum
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class AIProvider(str, Enum):
    """Supported AI provider types."""

    GEMINI = "gemini"
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    LLAMACPP = "llamacpp"


# -----------------------------------------------------------------------------
# User AI Configuration Schemas
# -----------------------------------------------------------------------------


class UserAIConfigBase(BaseModel):
    """Base schema for AI configuration."""

    preferred_provider: AIProvider = Field(
        default=AIProvider.OPENAI, description="Default AI provider"
    )
    temperature: float = Field(
        default=0.7, ge=0.0, le=2.0, description="AI creativity level"
    )
    max_tokens: int = Field(
        default=4000,
        ge=-1,
        le=32000,
        description="Max response tokens (-1 = unlimited)",
    )


class UserAIConfigCreate(UserAIConfigBase):
    """Schema for creating/updating AI configuration."""

    openai_api_key: Optional[str] = Field(default=None, max_length=512)
    gemini_api_key: Optional[str] = Field(default=None, max_length=512)
    openrouter_api_key: Optional[str] = Field(default=None, max_length=512)
    llama_cpp_url: str = Field(default="http://192.168.1.198:8085", max_length=512)
    llama_cpp_api_key: Optional[str] = Field(default=None, max_length=512)
    llama_cpp_use_mcp_search: bool = Field(
        default=False, description="Enable MCP Brave search grounding"
    )

    openai_model: str = Field(default="gpt-4o-mini", max_length=128)
    gemini_model: str = Field(default="gemini-1.5-flash", max_length=128)
    openrouter_model: str = Field(
        default="google/gemini-2.0-flash-exp:free", max_length=256
    )
    llama_cpp_model: str = Field(
        default="Qwen3.5-122B-A10B-UD-Q3_K_XL-00001-of-00003.gguf", max_length=256
    )

    # Auto-generation settings
    auto_generation_enabled: Optional[bool] = Field(
        default=None, description="Enable automatic weekly generation"
    )
    auto_gen_leftovers_count: Optional[int] = Field(
        default=None, ge=0, le=7, description="Number of leftover meals per week"
    )
    auto_gen_favorites_count: Optional[int] = Field(
        default=None, ge=0, le=7, description="Number of favorite meals per week"
    )
    auto_gen_auto_approve: Optional[bool] = Field(
        default=None, description="Auto-approve with MCP recipe search"
    )


class UserAIConfigResponse(UserAIConfigBase):
    """Response schema (masks API keys)."""

    id: int
    user_id: int

    # Masked for security
    openai_api_key: str = "********"
    gemini_api_key: str = "********"
    openrouter_api_key: str = "********"
    llama_cpp_url: str = Field(default="http://192.168.1.198:8085")
    llama_cpp_api_key: str = "********"

    # Model preferences (visible)
    openai_model: str = Field(default="gpt-4o-mini", max_length=128)
    gemini_model: str = Field(default="gemini-1.5-flash", max_length=128)
    openrouter_model: str = Field(
        default="google/gemini-2.0-flash-exp:free", max_length=256
    )
    llama_cpp_model: str = Field(
        default="Qwen3.5-122B-A10B-UD-Q3_K_XL-00001-of-00003.gguf", max_length=256
    )
    llama_cpp_use_mcp_search: bool = Field(
        default=False, description="Enable MCP Brave search grounding"
    )

    # Auto-generation settings
    auto_generation_enabled: bool = Field(default=False)
    auto_gen_leftovers_count: int = Field(default=2, ge=0, le=7)
    auto_gen_favorites_count: int = Field(default=1, ge=0, le=7)
    auto_gen_auto_approve: bool = Field(default=True)


class ProviderHealthResponse(BaseModel):
    """AI provider health check response."""

    healthy: bool
    provider: Optional[str] = None
    model: Optional[str] = None
    error: Optional[str] = None
    details: Optional[dict[str, Any]] = None


# -----------------------------------------------------------------------------
# Generation Request Schemas
# -----------------------------------------------------------------------------


class WeeklyPlanGenerateRequest(BaseModel):
    """Request to generate a weekly meal plan."""

    dietary_restrictions: Optional[List[str]] = Field(
        default=None, description="e.g., vegetarian, gluten-free"
    )
    cuisine_preferences: Optional[List[str]] = Field(
        default=None, description="e.g., Italian, Mexican"
    )
    include_leftovers: bool = Field(
        default=False, description="Include leftover meals in plan"
    )
    leftovers_frequency_days: Optional[int] = Field(default=None, ge=1, le=30)
    leftovers_count: int = Field(
        default=0, ge=0, le=7, description="Number of leftover meals per week"
    )
    favorites_count: int = Field(
        default=0,
        ge=0,
        le=7,
        description="Number of favorite/crowd-pleasing meals per week",
    )


class SingleMealGenerateRequest(BaseModel):
    """Request to generate a single meal."""

    meal_type: str = Field(default="lunch", pattern="^(lunch|dinner)$")
    dietary_restrictions: Optional[List[str]] = Field(default=None)
    cuisine_preference: Optional[str] = Field(default=None, max_length=100)
    use_leftovers: bool = Field(default=False)


class MealRerollRequest(BaseModel):
    """Request to reroll a meal."""

    week_plan_slot_id: int
    original_meal_id: int
    dietary_restrictions: Optional[List[str]] = Field(default=None)
    cuisine_preference: Optional[str] = Field(default=None, max_length=100)
    keep_instructions: bool = Field(
        default=True, description="Keep original recipe instructions"
    )


# -----------------------------------------------------------------------------
# Task Tracking Schemas
# -----------------------------------------------------------------------------


class AIJobStatus(str, Enum):
    """AI job status values."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AITaskResponse(BaseModel):
    """AI task status response."""

    id: int
    user_id: int
    task_type: str
    status: AIJobStatus
    parameters_json: Optional[str] = None
    result_week_plan_id: Optional[int] = None
    result_meal_id: Optional[int] = None
    error_message: Optional[str] = None
    provider_used: Optional[str] = None
    raw_response: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


# -----------------------------------------------------------------------------
# Meal/Plan Response Schemas (reused from existing models)
# -----------------------------------------------------------------------------


class GeneratedMealResponse(BaseModel):
    """Generated meal response."""

    id: int
    user_id: int
    title: str
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: str
    instructions: Optional[str] = None
    ingredients_json: Optional[str] = None
    prep_time_minutes: Optional[int] = None
    servings: Optional[int] = None
    is_ai_generated: bool
    week_plan_id: Optional[int] = None
    day_of_week: Optional[str] = None  # Monday, Tuesday, etc.
    created_at: datetime


class WeeklyPlanResponse(BaseModel):
    """Weekly plan response with embedded meals."""

    id: int
    user_id: int
    name: str
    modifiers_snapshot: Optional[str] = None
    created_at: datetime
    meals: List[GeneratedMealResponse]  # Embedded meal data


class WeeklyPlanGenerationResult(BaseModel):
    """Full generation result including plan and meals."""

    week_plan: dict  # Serialized WeekPlan
    meals: List[dict]  # Serialized Meal objects
    task_id: Optional[int] = None


# -----------------------------------------------------------------------------
# Two-Step Workflow Schemas
# -----------------------------------------------------------------------------


class WeeklyPlanGenerateTitlesOnlyRequest(BaseModel):
    """Request to generate weekly plan titles only (no recipe details)."""

    dietary_restrictions: Optional[List[str]] = Field(
        default=None, description="e.g., vegetarian, gluten-free"
    )
    cuisine_preferences: Optional[List[str]] = Field(
        default=None, description="e.g., Italian, Mexican"
    )
    include_leftovers: bool = Field(
        default=False, description="Include leftover meals in plan"
    )
    leftovers_frequency_days: Optional[int] = Field(default=None, ge=1, le=30)
    leftovers_count: int = Field(
        default=0, ge=0, le=7, description="Number of leftover meals per week"
    )
    favorites_count: int = Field(
        default=0,
        ge=0,
        le=7,
        description="Number of favorite/crowd-pleasing meals per week",
    )
    modifier_ids: Optional[List[int]] = Field(
        default=None, description="IDs of plan modifiers to apply as AI instructions"
    )


class DraftMealInfo(BaseModel):
    """Basic meal info for draft status (no ingredients/instructions)."""

    id: int
    user_id: int
    title: str
    description: Optional[str] = None
    cuisine_type: Optional[str] = None
    meal_type: str  # lunch or dinner
    day_of_week: Optional[str] = Field(
        default=None, max_length=20, description="Day of week (e.g., Monday, Tuesday)"
    )
    is_leftover: bool = Field(default=False)
    source_meal_id: Optional[int] = Field(
        default=None, description="ID of the original meal this leftover copies from"
    )
    week_plan_id: Optional[int] = None
    status: str  # "draft", "approved", "completed", "rejected"
    created_at: datetime


class TitlesOnlyWeeklyPlanResponse(BaseModel):
    """Response for titles-only weekly plan generation."""

    success: bool
    week_plan: dict  # WeekPlan data
    draft_meals: List[DraftMealInfo]  # Meal IDs and titles only


class CommitAndApproveRequest(BaseModel):
    """Request to commit a cached plan to DB and approve one meal slot."""

    task_id: int = Field(description="ID of the completed title-generation task")
    day_of_week: str = Field(
        description="Day of week for the meal to approve (e.g. 'Monday')",
        max_length=20,
    )
    slot: str = Field(
        description="Meal slot to approve ('lunch' or 'dinner')",
        pattern="^(lunch|dinner)$",
    )
    use_mcp_search: bool = Field(
        default=True, description="Use MCP Brave search for real recipes"
    )
    week_start: Optional[str] = Field(
        default=None,
        description=(
            "Target week Monday in ISO format (YYYY-MM-DD). "
            "Falls back to the current week when omitted."
        ),
    )


class ApproveMealRequest(BaseModel):
    """Request to approve a meal slot and fill recipe details."""

    use_mcp_search: bool = Field(
        default=True, description="Use MCP Brave search for real recipes"
    )


class ApproveMealResponse(BaseModel):
    """Response after approving a meal slot."""

    success: bool
    message: str
    meal: dict  # Full Meal data with ingredients, instructions, etc.


class TaskQueueHealthResponse(BaseModel):
    """Task queue health and statistics."""

    total_queued: int = Field(ge=0, description="Number of queued tasks")
    total_processing: int = Field(ge=0, description="Number of processing tasks")
    total_completed: int = Field(ge=0, description="Tasks completed in last 24 hours")
    scheduler_status: str = Field(default="running", description="Scheduler status")


class SchedulerTestResponse(BaseModel):
    """Response from a scheduler AI connectivity test."""

    success: bool
    provider: str
    model: str
    seed: int
    response: str
    error: Optional[str] = None


class SchedulerTriggerResponse(BaseModel):
    """Response from a manual scheduler trigger."""

    triggered: bool = Field(description="Whether the scheduler check ran")
    users_checked: int = Field(ge=0, description="Number of scheduled users evaluated")
    tasks_queued: int = Field(ge=0, description="Number of generation tasks queued")
    task_ids: List[int] = Field(default_factory=list, description="IDs of queued tasks")
    message: str = Field(description="Human-readable result summary")


# -----------------------------------------------------------------------------
# End of Schemas
# -----------------------------------------------------------------------------
