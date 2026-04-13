"""OpenAI/ChatGPT AI provider implementation."""

from typing import Any, List, Optional

from openai import AsyncOpenAI

from app.core.ai.base import (
    BaseAIProvider,
    GeneratedMeal,
    MealTitleData,
    WeeklyMealPlan,
    AIProvider,
)


class OpenAIAIProvider(BaseAIProvider):
    """OpenAI API provider for meal planning.

    Works with both official OpenAI API and self-hosted endpoints
    that implement the OpenAI-compatible API format.

    Note: Two-phase generation (MCP search grounding) is only available
    in LlamaCpp provider. This provider uses direct LLM generation.
    """

    @property
    def provider_name(self) -> AIProvider:
        """Return the provider type."""
        return AIProvider.OPENAI

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize OpenAI provider.

        Args:
            config: Required keys:
                - api_key: OpenAI API key or compatible service
            Optional keys:
                - model: Model name (default "gpt-4o-mini")
                - base_url: Custom base URL for compatible endpoints
                - temperature: Generation creativity 0.0-2.0 (default 0.7)
                - max_tokens: Maximum tokens in response (default 4000)
        """
        self.api_key = config.get("api_key")
        self.model_name = config.get("model", "gpt-4o-mini")
        self.base_url = config.get("base_url")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 4000)

        if not self.api_key:
            raise ValueError("OpenAI API key is required")

        # Use base_url only if provided (for third-party endpoints)
        client_kwargs: dict[str, Any] = {"api_key": self.api_key}
        if self.base_url:
            client_kwargs["base_url"] = self.base_url

        self.client = AsyncOpenAI(**client_kwargs)

    async def generate_meal_titles(
        self,
        user_preferences: dict[str, Any],
        modifiers: Optional[dict[str, Any]] = None,
    ) -> List[MealTitleData]:
        """Generate meal titles with brief descriptions (Phase 1).

        Generates meal names and brief descriptions for all 14 slots (7 days x 2 meals).
        Full recipe details are filled in during Phase 2 (approval).

        Args:
            user_preferences: User's dietary and cuisine preferences
            modifiers: Additional configuration including leftovers_count, favorites_count

        Returns:
            List of MealTitleData with title, description, cuisine_type for each slot.
        """
        import json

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
                    f"Include {favorites_count} crowd-pleasing family favourite meals."
                )

        if modifier_texts:
            prompt_parts.append("Additional constraints (STRICTLY APPLY):")
            for text in modifier_texts:
                prompt_parts.append(f"- {text}")

        prompt = "\n".join(prompt_parts)

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON array. No markdown or extra text.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=min(self.max_tokens, 3000),
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenAI API")

        raw = json.loads(content)
        # Handle both {"meals": [...]} and [...] response formats
        if isinstance(raw, dict):
            items = (
                raw.get("meals")
                or raw.get("plan")
                or raw.get("week")
                or list(raw.values())[0]
            )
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
        """Generate a complete weekly meal plan via OpenAI.

        Args:
            user_preferences: User's dietary restrictions and cuisine preferences
            modifiers: Additional configuration like leftovers settings

        Returns:
            WeeklyMealPlan with 14 meal slots (lunch and dinner for 7 days)
        """
        import json

        mods = modifiers or {}

        # Build prompt with constraints from user preferences and modifiers
        dietary_restrictions = user_preferences.get("dietary_restrictions", [])
        cuisine_prefs = user_preferences.get("cuisine_preferences", [])
        include_leftovers = mods.get("include_leftovers", False)
        leftover_freq = mods.get("leftovers_frequency_days")

        prompt_parts = [
            "Create a weekly meal plan with lunch and dinner for 7 days (Monday-Sunday).",
            "Return EXACTLY this JSON array with 14 entries:",
            "[",
            '  {"day_of_week": "Monday", "slot": "lunch", "title": "...", "description": "...", "cuisine_type": "...", "ingredients": [...], "instructions": "...", "prep_time_minutes": 30, "servings": 2, "source_url": null, "is_leftover": false}',
            "]",
        ]

        if dietary_restrictions:
            prompt_parts.append(
                f"Dietary restrictions: {', '.join(dietary_restrictions)}"
            )

        if cuisine_prefs:
            prompt_parts.append(f"Cuisine preferences: {', '.join(cuisine_prefs)}")

        if include_leftovers:
            freq_text = (
                f"every {leftover_freq} days" if leftover_freq else "occasionally"
            )
            prompt_parts.append(f"Include some leftover meals ({freq_text}).")

        prompt = "\n".join(prompt_parts)

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON. No markdown or extra text.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenAI API")

        meal_data = json.loads(content)
        return self._parse_weekly_plan_response(meal_data)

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
            use_leftovers: Whether to generate a leftover-based meal.

        Returns:
            GeneratedMeal with full recipe details.
        """
        import json

        mods = modifiers or {}

        dietary_restrictions = mods.get("dietary_restrictions", [])
        cuisine_preference = mods.get("cuisine_preference")
        meal_title = mods.get("meal_title")
        final_use_leftovers = False if use_leftovers is None else use_leftovers

        if meal_title:
            prompt_parts = [
                f'Generate a detailed recipe for "{meal_title}" as a {meal_type}.',
                "Search for the authentic recipe and provide complete ingredients and step-by-step instructions.",
            ]
        else:
            prompt_parts = [f"Generate a detailed {meal_type} recipe."]

        if dietary_restrictions:
            prompt_parts.append(
                f"Dietary restrictions: {', '.join(dietary_restrictions)}"
            )

        if cuisine_preference:
            prompt_parts.append(f"Cuisine preference: {cuisine_preference}")

        if final_use_leftovers:
            prompt_parts.append("Prioritize leftover-friendly meals.")

        prompt_parts.extend(
            [
                "",
                "Return JSON with these fields:",
                "title, description, cuisine_type, ingredients (JSON array of strings with quantities), instructions (step-by-step), prep_time_minutes, servings",
            ]
        )

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON. No markdown.",
                },
                {"role": "user", "content": "\n".join(prompt_parts)},
            ],
            temperature=self.temperature,
            max_tokens=2048,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenAI API")

        meal_dict = json.loads(content)
        return self._extract_meal(meal_dict, meal_type)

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

        Returns:
            New GeneratedMeal that differs from original.
        """
        import json

        # Convert original_meal to dict format if needed
        if isinstance(original_meal, GeneratedMeal):
            meal_dict = {
                "title": original_meal.title,
                "cuisine_type": original_meal.cuisine_type,
            }
        else:
            meal_dict = dict(original_meal) if isinstance(original_meal, dict) else {}

        kc = keep_constraints or {}

        prompt_parts = [
            "Generate a completely different recipe.",
            f"Meal type: {kc.get('meal_type', 'lunch')}",
        ]

        if "cuisine_preference" not in kc and meal_dict.get("cuisine_type"):
            prompt_parts.append(f"Cuisine: {meal_dict['cuisine_type']}")

        for r in kc.get("dietary_restrictions", []):
            prompt_parts.append(f"Dietary: {r}")

        if original_title := meal_dict.get("title"):
            prompt_parts.extend(
                [
                    f"Original was '{original_title}'. Make it DIFFERENT.",
                    'Return JSON: {"title": "...", "cuisine_type": "...", "ingredients": [...], "instructions": "..."}',
                ]
            )

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": "Respond ONLY with valid JSON. No markdown.",
                },
                {"role": "user", "content": "\n".join(prompt_parts)},
            ],
            temperature=min(self.temperature + 0.2, 1.5),
            max_tokens=2048,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from OpenAI API")

        meal_dict_response = json.loads(content)
        return self._extract_meal(meal_dict_response, kc.get("meal_type", "lunch"))

    def get_health_status(self) -> dict[str, Any]:
        """Check if the AI provider is available and responsive.

        Returns:
            Dictionary with health check results.
        """
        try:
            import asyncio

            # Make a minimal test call
            async def check():
                response = await self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": "Hi"}],
                    max_tokens=10,
                )
                return response.choices[0].message.content is not None

            success = asyncio.get_event_loop().run_until_complete(check())

            if success:
                return {
                    "provider": "openai",
                    "status": "healthy",
                    "model": self.model_name,
                }
            else:
                return {
                    "provider": "openai",
                    "status": "unhealthy",
                    "error": "API returned empty response",
                }
        except Exception as e:
            return {
                "provider": "openai",
                "status": "unhealthy",
                "error": str(e),
            }

    # =============================================================================
    # Helper Methods
    # =============================================================================

    @staticmethod
    def _parse_weekly_plan_response(meal_data: list[dict[str, Any]]) -> WeeklyMealPlan:
        """Parse weekly plan from JSON response."""
        slots: WeeklyMealPlan = []
        for item in meal_data:
            meal_slot: dict[str, Any] = {
                "day_of_week": item.get("day_of_week", "Monday"),
                "slot": item.get("slot", "lunch"),
                "meal": OpenAIAIProvider._extract_static_meal(
                    item, item.get("slot", "lunch")
                ),
            }
            slots.append(meal_slot)
        return slots

    @staticmethod
    def _extract_static_meal(
        meal_data: dict[str, Any], default_meal_type: str = "lunch"
    ) -> GeneratedMeal:
        """Extract GeneratedMeal from parsed data - static helper."""
        ingredients = meal_data.get("ingredients", [])
        if isinstance(ingredients, str):
            try:
                import json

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

    def _extract_meal(
        self, meal_data: dict[str, Any], default_meal_type: str = "lunch"
    ) -> GeneratedMeal:
        """Extract GeneratedMeal from parsed data - instance method."""
        return OpenAIAIProvider._extract_static_meal(meal_data, default_meal_type)
