"""AI Provider base interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class AIProvider(str, Enum):
    """Supported AI provider types for meal planning generation."""

    GEMINI = "gemini"
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    LLAMACPP = "llamacpp"


@dataclass
class GeneratedMeal:
    """Structured meal output from any AI provider.

    Contains all recipe details needed to persist a complete meal record.
    """

    title: str
    description: str
    cuisine_type: str
    meal_type: str  # "lunch" or "dinner"
    ingredients: List[str]
    instructions: str
    prep_time_minutes: int
    servings: int
    source_url: Optional[str] = None


@dataclass
class MealTitleData:
    """Lightweight meal title data for Phase 1 (menu generation).

    Only contains the essentials - no ingredients or instructions.
    These will be filled in during Phase 2 with MCP search grounding.
    """

    day_of_week: str  # Monday-Sunday
    slot: str  # "lunch" or "dinner"
    title: str
    cuisine_type: Optional[str] = None
    description: Optional[str] = None
    is_leftover: bool = False


WeeklyMealPlan = List[Dict[str, Any]]
"""Type alias for weekly meal plan data returned by AI providers.

Each dict represents a day's meal slots with structure:
{
    "day_of_week": str,  # Monday-Sunday
    "slot": str,         # "lunch" or "dinner"
    "meal": GeneratedMeal dict
}
"""


class BaseAIProvider(ABC):
    """Abstract base class for AI meal planning providers.

    All provider implementations must inherit from this class and implement
    the four abstract methods for generating weekly plans, single meals,
    rerolling meals, and health checks.

    Generation supports two modes:
    1. Fast mode: Generate only meal titles (Phase 1) - uses small models
    2. Grounded mode: Full recipes with MCP search (Phase 2) - slower but higher quality
    """

    provider_name: AIProvider

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize provider with configuration.

        Args:
            config: Dictionary of provider-specific configuration.
                    Typically contains 'api_key', 'model', etc.
        """
        self.config = config

    @abstractmethod
    async def generate_weekly_meal_plan(
        self,
        user_preferences: dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
    ) -> WeeklyMealPlan:
        """Generate a weekly meal plan (7 days of lunches/dinners).

        Args:
            user_preferences: User's dietary and cuisine preferences.
                              Format: {"dietary_restrictions": [...], "cuisine_preferences": [...]}
            modifiers: Additional configuration like leftovers settings.
                       Format: {"include_leftovers": bool, "leftovers_frequency_days": int}

        Returns:
            Weekly meal plan as list of slot entries:
            [
                {
                    "day_of_week": "Monday",
                    "slot": "lunch",
                    "meal": {...GeneratedMeal data...}
                },
                ... (14 total entries)
            ]
        """
        pass

    @abstractmethod
    async def generate_meal_titles(
        self,
        user_preferences: dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
    ) -> List[MealTitleData]:
        """Generate meal titles only (Phase 1 of two-phase generation).

        This faster operation generates only meal names without ingredients/instructions.
        Phase 2 will use MCP search to ground each title with real recipe data.

        Args:
            user_preferences: User's dietary and cuisine preferences.
            modifiers: Additional configuration like leftovers settings.

        Returns:
            List of MealTitleData objects (14 total for weekly plan).
        """
        pass

    @abstractmethod
    async def generate_single_meal(
        self,
        meal_type: str,
        modifiers: Optional[dict[str, Any]] = None,
        use_leftovers: bool | None = None,
    ) -> GeneratedMeal:
        """Generate a single meal (for manual creation or special cases).

        Args:
            meal_type: Type of meal ("lunch" or "dinner").
            modifiers: Preferences and constraints.
                       Format: {"dietary_restrictions": [...], "cuisine_preference": str}
            use_leftovers: Whether to generate a leftover-based meal.

        Returns:
            GeneratedMeal with full recipe details.
        """
        pass

    @abstractmethod
    async def reroll_meal(
        self,
        original_meal: GeneratedMeal | dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
        keep_constraints: Optional[dict[str, Any]] = None,
    ) -> GeneratedMeal:
        """Generate an alternative version of an existing meal.

        Args:
            original_meal: The meal being rerolled (GeneratedMeal or dict).
            modifiers: New constraints/preferences for reroll.
            keep_constraints: Optional constraints to preserve from original.
                              Format: {"meal_type": str, "cuisine_preference": str}

        Returns:
            New GeneratedMeal that differs from original.
        """
        pass

    @abstractmethod
    def get_health_status(self) -> dict[str, Any]:
        """Check if the AI provider is available and responsive.

        Returns:
            Dictionary with health check results:
            {
                "provider": str,  # Provider name
                "status": str,    # "healthy" or "unhealthy"
                "model": Optional[str],  # Current model name
                "error": Optional[str],   # Error message if unhealthy
            }
        """
        pass

    async def __aenter__(self) -> "BaseAIProvider":
        """Async context manager entry - default no-op."""
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit - default no-op."""
        pass


def get_ai_provider(provider: AIProvider, config: dict) -> BaseAIProvider:
    """Factory function to instantiate the correct AI provider.

    Args:
        provider: The AIProvider enum value indicating which provider to use
        config: Configuration dictionary passed to the provider constructor

    Returns:
        Initialized provider instance of the correct type

    Raises:
        ValueError: If the provider type is not supported

    Example:
        >>> from app.core.ai.base import get_ai_provider, AIProvider
        >>> config = {"api_key": "sk-...", "model": "gpt-4o-mini"}
        >>> provider = get_ai_provider(AIProvider.OPENAI, config)
    """
    # Lazy imports - only import the requested provider to avoid loading all providers
    # This prevents issues with providers that have optional dependencies

    if provider == AIProvider.GEMINI:
        from app.core.ai.gemini_provider import GeminiAIProvider

        return GeminiAIProvider(config)
    elif provider == AIProvider.OPENAI:
        from app.core.ai.openai_provider import OpenAIAIProvider

        return OpenAIAIProvider(config)
    elif provider == AIProvider.OPENROUTER:
        from app.core.ai.openrouter_provider import OpenRouterAIProvider

        return OpenRouterAIProvider(config)
    elif provider == AIProvider.LLAMACPP:
        from app.core.ai.llama_cpp_provider import LlamaCppAIProvider

        return LlamaCppAIProvider(config)
    else:
        raise ValueError(f"Unsupported AI provider: {provider}")


__all__ = [
    "AIProvider",
    "GeneratedMeal",
    "WeeklyMealPlan",
    "BaseAIProvider",
    "get_ai_provider",
]
