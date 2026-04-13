"""OpenRouter AI provider implementation.

OpenRouter provides unified access to multiple AI models (open source and
commercial) through a single API that mirrors OpenAI's format. This allows
users to:
- Try different models with one API key
- Use free-tier models when available
- Switch providers without changing code
"""

import json
from typing import Any, List, Optional

from openai import AsyncOpenAI

from app.core.ai.base import (
    BaseAIProvider,
    GeneratedMeal,
    MealTitleData,
    WeeklyMealPlan,
)


class OpenRouterAIProvider(BaseAIProvider):
    """OpenRouter API provider for meal planning.

    OpenRouter routes requests to various AI providers including:
    - Google Gemini (free and paid tiers)
    - Meta Llama models
    - Mistral models
    - And many others

    The same code works with any model that OpenRouter supports.
    """

    provider_name = "openrouter"

    def __init__(self, config: dict) -> None:
        """Initialize OpenRouter provider.

        Args:
            config: Required keys:
                - api_key: OpenRouter API key (free tier available at openrouter.ai)
            Optional keys:
                - model: Model identifier (default "google/gemini-2.0-flash-exp:free")
                - base_url: API endpoint (default "https://openrouter.ai/api/v1")
                - temperature: Generation creativity 0.0-2.0 (default 0.7)
                - max_tokens: Maximum tokens in response (default 4000)

        Example Model Identifiers:
            - google/gemini-2.0-flash-exp:free  (Free tier)
            - mistralai/mistral-nemo:free       (Free tier)
            - meta-llama/llama-3-70b-instruct   (Paid)
            - anthropic/claude-3-haiku          (Paid)
        """
        self.api_key = config.get("api_key")
        self.model_name = config.get("model", "google/gemini-2.0-flash-exp:free")
        self.base_url = config.get("base_url", "https://openrouter.ai/api/v1")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 4000)

        if not self.api_key:
            raise ValueError("OpenRouter API key is required")

        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )

    def _validate_config(self) -> None:
        """Validate OpenRouter configuration."""
        if not self.api_key:
            raise ValueError("API key is required for OpenRouter")

    async def generate_meal_titles(
        self,
        user_preferences: dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
    ) -> List[MealTitleData]:
        """Generate meal titles with brief descriptions (Phase 1).

        Args:
            user_preferences: User's dietary and cuisine preferences
            modifiers: Additional configuration including leftovers_count, favorites_count

        Returns:
            List of MealTitleData with title, description, cuisine_type for each slot.
        """
        mods = modifiers or {}
        dietary_restrictions = user_preferences.get("dietary_restrictions", [])
        cuisine_prefs = user_preferences.get("cuisine_preferences", [])
        leftovers_count = int(mods.get("leftovers_count", 0))
        favorites_count = int(mods.get("favorites_count", 0))
        favorite_meal_titles: list[str] = mods.get("favorite_meal_titles", []) or []
        modifier_texts: list[str] = mods.get("modifier_texts", []) or []

        unique_count = max(1, 14 - leftovers_count)

        prompt_parts = [
            "Plan a full week of meals (Monday–Sunday, lunch + dinner = 14 slots).",
            f"Generate {unique_count} UNIQUE meal titles.",
        ]

        if leftovers_count > 0:
            prompt_parts += [
                f"Choose {leftovers_count} slot(s) to be LEFTOVERS of a meal earlier that week.",
                "For leftover slots: copy the source meal title, set is_leftover: true.",
            ]

        prompt_parts += [
            "Return EXACTLY a JSON array with 14 entries covering every day/slot.",
            'Each entry: {"day_of_week": "Monday", "slot": "lunch", "title": "...", "description": "1-2 sentence description", "cuisine_type": "...", "is_leftover": false}',
        ]

        if dietary_restrictions:
            prompt_parts.append(
                f"Dietary restrictions (MUST FOLLOW): {', '.join(dietary_restrictions)}"
            )

        if cuisine_prefs:
            prompt_parts.append(f"Cuisine preferences: {', '.join(cuisine_prefs)}")

        if favorites_count > 0:
            if favorite_meal_titles:
                titles_str = ", ".join(f'"{t}"' for t in favorite_meal_titles[:favorites_count])
                prompt_parts.append(
                    f"MUST include exactly {favorites_count} of the user's saved favourite meal(s). "
                    f"Use these exact titles (pick {favorites_count}): {titles_str}."
                )
            else:
                prompt_parts.append(
                    f"Include {favorites_count} crowd-pleasing family favourites."
                )

        if modifier_texts:
            prompt_parts.append("Additional constraints (STRICTLY APPLY):")
            for text in modifier_texts:
                prompt_parts.append(f"- {text}")

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON array. No markdown.",
                },
                {"role": "user", "content": "\n".join(prompt_parts)},
            ],
            temperature=self.temperature,
            max_tokens=min(self.max_tokens, 3000),
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenRouter")

        raw = json.loads(content)
        if isinstance(raw, dict):
            items = raw.get("meals") or raw.get("plan") or list(raw.values())[0]
        else:
            items = raw

        titles: List[MealTitleData] = []
        for item in items[:14]:
            titles.append(
                MealTitleData(
                    day_of_week=item.get("day_of_week", "Monday"),
                    slot=item.get("slot", "lunch"),
                    title=item.get("title", "Untitled Meal"),
                    cuisine_type=item.get("cuisine_type"),
                    description=item.get("description"),
                    is_leftover=bool(item.get("is_leftover", False)),
                )
            )
        return titles

    async def generate_weekly_meal_plan(
        self,
        user_preferences: dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
    ) -> WeeklyMealPlan:
        """Generate complete weekly meal plan via OpenRouter.

        Args:
            user_preferences: User's dietary restrictions and cuisine preferences
            modifiers: List of plan modifier text strings
            include_leftovers: Whether to schedule leftover meals
            leftovers_frequency: How often to schedule leftovers in days

        Returns:
            WeeklyMealPlan with 14 meal slots
        """
        mods = modifiers or {}
        include_leftovers = mods.get("include_leftovers", False)
        leftovers_frequency = mods.get("leftovers_frequency_days")
        modifier_texts = mods.get("modifier_texts", [])

        prompt = self._build_weekly_prompt(
            user_preferences, modifier_texts, include_leftovers, leftovers_frequency
        )

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON. No markdown.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenRouter")

        return self._parse_weekly_plan_response(content)

    async def generate_single_meal(
        self,
        meal_type: str,
        modifiers: Optional[dict[str, Any]] = None,
        use_leftovers: bool | None = None,
    ) -> GeneratedMeal:
        """Generate a single meal via OpenRouter.

        Args:
            meal_type: Type of meal ("lunch" or "dinner")
            dietary_restrictions: List of dietary restrictions
            cuisine_preference: Preferred cuisine type (optional)
            use_leftovers: Whether to prioritize leftover-friendly meals

        Returns:
            GeneratedMeal with complete recipe details
        """
        mods = modifiers or {}
        dietary_restrictions = mods.get("dietary_restrictions", [])
        cuisine_preference = mods.get("cuisine_preference")
        final_use_leftovers = False if use_leftovers is None else use_leftovers

        prompt = self._build_single_meal_prompt(
            meal_type, dietary_restrictions, cuisine_preference, final_use_leftovers
        )

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": "Respond ONLY with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=2048,
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenRouter")

        meal_data = json.loads(self._extract_json(content))
        return self._extract_meal(meal_data, meal_type)

    async def reroll_meal(
        self,
        original_meal: GeneratedMeal | dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
        keep_constraints: Optional[dict[str, Any]] = None,
    ) -> GeneratedMeal:
        """Generate alternative meal while preserving constraints.

        Args:
            original_meal: The meal being replaced (for context)
            keep_constraints: Constraints to maintain from the original

        Returns:
            New GeneratedMeal that satisfies the same constraints
        """
        kc = keep_constraints or {}
        if isinstance(original_meal, GeneratedMeal):
            meal_dict: dict[str, Any] = {
                "title": original_meal.title,
                "cuisine_type": original_meal.cuisine_type,
            }
        else:
            meal_dict = dict(original_meal) if isinstance(original_meal, dict) else {}

        prompt = self._build_reroll_prompt(meal_dict, kc)

        # Higher temperature for more variety in rerolls
        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": "Respond ONLY with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=min(self.temperature + 0.2, 1.5),
            max_tokens=2048,
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenRouter")

        meal_data = json.loads(self._extract_json(content))
        return self._extract_meal(meal_data, kc.get("meal_type", "lunch"))

    def get_health_status(self) -> dict:
        """Check OpenRouter API health with a test call."""
        try:
            import asyncio

            # Use a free-model for health check to avoid cost
            test_model = "mistralai/mistral-7b-instruct:free"

            test_response = asyncio.run(
                self.client.chat.completions.create(
                    model=test_model,
                    messages=[{"role": "user", "content": "test"}],
                    max_tokens=10,
                )
            )

            return {
                "provider": self.provider_name,
                "status": "healthy",
                "model": self.model_name,
                "endpoint": self.base_url,
            }
        except Exception as e:
            return {
                "provider": self.provider_name,
                "status": "unhealthy",
                "error": str(e),
            }

    def _build_weekly_prompt(
        self,
        user_preferences: dict,
        modifiers: List[str],
        include_leftovers: bool = False,
        leftovers_frequency: Optional[int] = None,
    ) -> str:
        """Build prompt for weekly meal plan generation."""
        parts = [
            "Create a weekly meal plan with lunch and dinner for 7 days (14 meals total).",
            "",
            "Return JSON array with this structure:",
            "[",
            "  {",
            '    "day_of_week": "Monday"|"Tuesday"|"Wednesday"|"Thursday"|"Friday"|"Saturday"|"Sunday",',
            '    "slot": "lunch"|"dinner",',
            '    "title": string,',
            '    "description": string,',
            '    "cuisine_type": string,',
            '    "ingredients": [string, ...],',
            '    "instructions": string (step by step),',
            '    "prep_time_minutes": integer,',
            '    "servings": integer,',
            '    "source_url": string or null,',
            '    "is_leftover": boolean',
            "  }",
            "] (14 items)",
        ]

        diet = user_preferences.get("dietary_restrictions", [])
        if diet:
            parts.extend(["", "Dietary restrictions:", *(f"- {d}" for d in diet)])

        cuisine_prefs = user_preferences.get("cuisine_preferences", [])
        if cuisine_prefs:
            parts.extend(
                ["", "Cuisine preferences:", *(f"- {c}" for c in cuisine_prefs)]
            )

        if modifiers:
            parts.extend(["", "Plan modifiers (STRICTLY APPLY):"])
            for m in modifiers:
                parts.append(f"- {m}")

        if include_leftovers:
            freq = (
                f"every {leftovers_frequency} days"
                if leftovers_frequency
                else "sparingly"
            )
            parts.extend(
                [
                    "",
                    f"Lifestyle constraint: Include some leftover meals ({freq}).",
                    'Set "is_leftover": true for these.',
                ]
            )

        return "\n".join(parts)

    def _build_single_meal_prompt(
        self,
        meal_type: str,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preference: Optional[str] = None,
        use_leftovers: bool = False,
    ) -> str:
        """Build prompt for single meal generation."""
        parts = [f"Generate a detailed {meal_type} recipe."]

        if dietary_restrictions:
            parts.extend(
                ["", "Dietary restrictions:", *(f"- {r}" for r in dietary_restrictions)]
            )

        if cuisine_preference:
            parts.extend(["", f"Cuisine preference: {cuisine_preference}"])

        if use_leftovers:
            parts.extend(["", "Prioritize leftover-friendly meals."])

        parts.extend(
            [
                "",
                "Return JSON with these fields: title, description, cuisine_type, ingredients (array), instructions, prep_time_minutes, servings",
            ]
        )

        return "\n".join(parts)

    def _build_reroll_prompt(
        self,
        original_meal: dict,
        keep_constraints: dict,
    ) -> str:
        """Build prompt for meal rerolling."""
        parts = [
            "Generate a different recipe with these exact constraints:",
        ]

        if keep_constraints.get("meal_type"):
            parts.append(f"- Meal type: {keep_constraints['meal_type']}")

        if keep_constraints.get("cuisine_preference"):
            parts.append(f"- Cuisine: {keep_constraints['cuisine_preference']}")

        if keep_constraints.get("dietary_restrictions"):
            for r in keep_constraints["dietary_restrictions"]:
                parts.append(f"- Diet: {r}")

        original_title = original_meal.get("title", "previous recipe")
        parts.extend(
            [
                f"\nOriginal meal was '{original_title}'. Make it completely different but respect the constraints.",
            ]
        )

        return "\n".join(parts)

    def _parse_weekly_plan_response(self, response_text: str) -> WeeklyMealPlan:
        """Parse weekly plan from JSON response."""
        json_str = self._extract_json(response_text)

        meal_data = json.loads(json_str)

        slots = WeeklyMealPlan()
        for item in meal_data:
            meal_slot: dict = {
                "day_of_week": item["day_of_week"],
                "slot": item.get("slot", "lunch"),
                "meal": self._extract_meal(item, item.get("slot", "lunch")),
            }
            slots.append(meal_slot)

        return slots

    def _extract_meal(
        self, meal_data: dict, default_meal_type: str = "lunch"
    ) -> GeneratedMeal:
        """Extract GeneratedMeal from parsed data."""
        ingredients = meal_data.get("ingredients", [])
        if isinstance(ingredients, str):
            try:
                ingredients = json.loads(ingredients)
            except (json.JSONDecodeError, TypeError):
                ingredients = [ingredients]

        return GeneratedMeal(
            title=meal_data.get("title", "Untitled Meal"),
            description=meal_data.get("description", ""),
            cuisine_type=meal_data.get("cuisine_type", "General"),
            meal_type=default_meal_type,
            ingredients=ingredients,
            instructions=meal_data.get("instructions", ""),
            prep_time_minutes=meal_data.get("prep_time_minutes", 30),
            servings=meal_data.get("servings", 2),
            source_url=meal_data.get("source_url"),
        )

    @staticmethod
    def _extract_json(text: str) -> str:
        """Extract JSON from text that may be wrapped in markdown code blocks."""
        if "```json" in text:
            start = text.find("```json") + len("```json")
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        if "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        start = text.find("[")
        if start == -1:
            start = text.find("{")

        end = text.rfind("]")
        if end == -1:
            end = text.rfind("}")

        if start != -1 and end != -1 and end > start:
            return text[start : end + 1]

        return text
