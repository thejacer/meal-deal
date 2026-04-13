"""Llama.cpp local server provider implementation with MCP search grounding.

Provides offline meal planning using locally running LLMs PLUS web search
grounding for high-quality recipes from real sources.

Server should be running with something like:
    python -m llama_cpp.server --model path/to/model.gguf --host 0.0.0.0 --port 8080

Or using ollama:
    ollama serve

Two-Phase Generation:
    Phase 1 (Fast): Generate meal TITLES only (~3 seconds)
    Phase 2 (Grounded): MCP Brave search for each title to get real recipes (~15 secs/meal)
"""

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from app.core.ai.base import (
    AIProvider,
    BaseAIProvider,
    GeneratedMeal,
    MealTitleData,
    WeeklyMealPlan,
)
from app.core.mcp.search import (
    MCPSearchClient,
    RecipeSearchResult,
    get_mcp_search_client,
)

logger = logging.getLogger(__name__)


class LlamaCppAIProvider(BaseAIProvider):
    """Llama.cpp local server provider for meal planning with MCP search."""

    DAYS_OF_WEEK = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    MEAL_SLOTS = ["lunch", "dinner"]

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialize llama.cpp provider.

        Args:
            config: Required keys:
                - base_url: URL of the local LLM server (default "http://localhost:8080")
            Optional keys:
                - model: Model identifier/name (default "llama-3.2-1B-Instruct")
                - temperature: Generation creativity 0.0-2.0 (default 0.7)
                - max_tokens: Maximum tokens in response (default 4000)
                - api_key: Optional auth token if server requires it
                - use_mcp_search: Whether to use MCP for recipe grounding (default False)
        """
        self.base_url = config.get("base_url", "http://localhost:8080")
        self.model_name = config.get("model", "llama-3.2-1B-Instruct")
        self.temperature = config.get("temperature", 0.7)
        # -1 means "unlimited" — we use _UNLIMITED_TOKENS (8192) in requests
        # because llama.cpp requires a finite value and hangs if none is given.
        raw_max = config.get("max_tokens", 4000)
        self.max_tokens: int | None = None if raw_max == -1 else raw_max
        self.api_key = config.get("api_key")
        self.use_mcp_search = config.get("use_mcp_search", False)

        headers = {}
        if self.api_key:
            # LlamaCPP server uses x-api-key header (not Authorization Bearer)
            headers["x-api-key"] = self.api_key

        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=10.0, read=600.0, write=60.0, pool=10.0),
            headers=headers,
        )
        self._mcp_client: MCPSearchClient | None = None
        self._last_raw_response: str = ""  # Stored for debugging after each call

    @property
    def provider_name(self) -> AIProvider:
        """Return the provider type."""
        return AIProvider.LLAMACPP

    def _init_mcp(self) -> MCPSearchClient:
        """Initialize MCP search client lazily."""
        if self._mcp_client is None:
            self._mcp_client = get_mcp_search_client()
        return self._mcp_client

    async def generate_weekly_meal_plan(
        self,
        user_preferences: dict[str, Any],
        modifiers: dict[str, Any] | None = None,
    ) -> WeeklyMealPlan:
        """Generate a full weekly meal plan with grounded recipes."""
        mods = modifiers or {}

        # Phase 1: Generate just titles
        title_data = await self.generate_meal_titles(user_preferences, mods)

        # Phase 2: Ground each title with MCP search if enabled
        if self.use_mcp_search and title_data:
            try:
                return await self._ground_titles_with_mcp(title_data, user_preferences)
            except Exception as e:
                logger.warning(f"MCP grounding failed: {e}")

        # Fallback: Use local LLM for full recipe generation
        return await self._generate_full_recipes(title_data, user_preferences)

    # Large token budget used when the user selects "unlimited".
    # llama.cpp requires a finite value; 8192 is enough for any meal plan response
    # while still allowing the model to finish its thinking block.
    _UNLIMITED_TOKENS = 8192

    def _build_request(self, messages: list[dict], temperature: float) -> dict:
        """Build a chat completion request dict."""
        return {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": self.max_tokens
            if self.max_tokens is not None
            else self._UNLIMITED_TOKENS,
            # Disable chain-of-thought for Qwen3 and other thinking models.
            # Prevents the model from spending all tokens on reasoning text
            # instead of producing the required JSON output.
            "enable_thinking": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }

    async def generate_meal_titles(
        self,
        user_preferences: dict[str, Any],
        modifiers: dict[str, Any] | None = None,
    ) -> list[MealTitleData]:
        """Generate meal titles only (Phase 1 - fast mode)."""
        mods = modifiers or {}
        prompt = self._build_title_prompt(user_preferences, mods)

        logger.info(
            f"Generating meal titles for {self.model_name} "
            f"(max_tokens={self.max_tokens or 'unlimited'}, "
            f"temperature={min(self.temperature + 0.2, 1.2):.1f})"
        )
        logger.info(f"Title prompt:\n{prompt}")

        try:
            response = await self.client.post(
                "/v1/chat/completions",
                json=self._build_request(
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a meal planning assistant. "
                                "Output ONLY a valid JSON array, nothing else. "
                                "Do not explain, do not think out loud, do not use markdown. "
                                "Your entire response must be the JSON array and nothing else."
                            ),
                        },
                        # /no_think prefix disables chain-of-thought on Qwen3
                        # and compatible models served via llama.cpp
                        {"role": "user", "content": "/no_think\n" + prompt},
                    ],
                    temperature=min(self.temperature + 0.2, 1.2),
                ),
            )
        except Exception as e:
            raise RuntimeError(
                f"Cannot reach LLM server at {self.base_url}. "
                f"Check that it is running and accessible. Error: {e}"
            ) from e

        if response.status_code != 200:
            raise RuntimeError(
                f"LLM server at {self.base_url} returned HTTP {response.status_code}. "
                f"Response: {response.text[:300]}"
            )

        raw_msg = response.json()["choices"][0]["message"]
        raw_content_field = (raw_msg.get("content") or "").strip()
        raw_reasoning_field = (raw_msg.get("reasoning_content") or "").strip()

        # Store both fields for debugging
        self._last_raw_response = raw_content_field or raw_reasoning_field
        logger.info(
            f"Raw LLM response — content: {len(raw_content_field)} chars, "
            f"reasoning_content: {len(raw_reasoning_field)} chars"
        )

        content = self._extract_content(raw_msg)
        logger.debug(f"Extracted content (first 500): {content[:500]}")
        parsed = self._parse_title_response(content)

        # If the primary field produced nothing, try the other field.
        # Some models put the JSON in reasoning_content and thinking in content
        # (or vice-versa depending on server config).
        if (
            not parsed
            and raw_reasoning_field
            and raw_reasoning_field != raw_content_field
        ):
            logger.warning(
                "Primary content field yielded no meals — retrying with reasoning_content"
            )
            alt_msg = dict(raw_msg)
            alt_msg["content"] = raw_reasoning_field
            alt_msg["reasoning_content"] = ""
            alt_content = self._extract_content(alt_msg)
            parsed = self._parse_title_response(alt_content)

        logger.info(f"Parsed {len(parsed)} meal titles")
        return parsed

    async def generate_single_meal(
        self,
        meal_type: str,
        modifiers: dict[str, Any] | None = None,
        use_leftovers: bool | None = None,
    ) -> GeneratedMeal:
        """Generate a single meal with MCP search grounding."""
        mods = modifiers or {}
        meal_title = mods.get("meal_title") or f"{meal_type.title()} Dish"
        cuisine = mods.get("cuisine_preference", "")
        dietary = mods.get("dietary_restrictions", [])
        search_context = mods.get("search_context", "")

        system_prompt = (
            "Return ONLY valid JSON with these exact fields: "
            "title (string), description (string), cuisine_type (string), "
            "ingredients (JSON array of strings with quantities), "
            "instructions (string — use \\n between steps, NOT actual newlines), "
            "prep_time_minutes (integer), servings (integer). "
            "No markdown, no extra text, no trailing commas."
        )

        user_parts = [f'Generate the full recipe for "{meal_title}" as a {meal_type}.']
        if cuisine:
            user_parts.append(f"Cuisine: {cuisine}.")
        if dietary:
            user_parts.append(f"Dietary restrictions: {', '.join(dietary)}.")
        if search_context:
            user_parts.append(
                f"Use this context to inform the recipe: {search_context[:400]}"
            )
        user_parts.append("Return ONLY the JSON object.")

        response = await self.client.post(
            "/v1/chat/completions",
            json=self._build_request(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": " ".join(user_parts)},
                ],
                temperature=self.temperature,
            ),
        )

        if response.status_code != 200:
            raise RuntimeError(f"LLM server error: {response.text}")

        msg = response.json()["choices"][0]["message"]
        content = self._extract_content(msg)
        meal_dict = json.loads(
            self._fix_json(self._extract_json(content, prefer_object=True))
        )

        return GeneratedMeal(
            title=meal_dict.get("title", meal_title),
            description=meal_dict.get("description", ""),
            cuisine_type=meal_dict.get("cuisine_type", cuisine or "General"),
            meal_type=meal_type,
            ingredients=meal_dict.get("ingredients", []),
            instructions=meal_dict.get("instructions", ""),
            prep_time_minutes=meal_dict.get("prep_time_minutes", 30),
            servings=meal_dict.get("servings", 2),
            source_url=None,
        )

    async def reroll_meal(
        self,
        original_meal: GeneratedMeal | dict[str, Any],
        modifiers: dict[str, Any] | None = None,
        keep_constraints: dict[str, Any] | None = None,
    ) -> GeneratedMeal:
        """Generate an alternative version of an existing meal."""
        if isinstance(original_meal, GeneratedMeal):
            meal_dict = {
                "title": original_meal.title,
                "cuisine_type": original_meal.cuisine_type,
                "ingredients": original_meal.ingredients,
            }
        else:
            meal_dict = dict(original_meal) if isinstance(original_meal, dict) else {}

        mods = modifiers or {}
        constraints = keep_constraints or {}

        prompt = self._build_reroll_prompt(meal_dict, constraints)

        response = await self.client.post(
            "/v1/chat/completions",
            json=self._build_request(
                messages=[
                    {
                        "role": "system",
                        "content": "Return ONLY valid JSON. No markdown.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=min(self.temperature + 0.2, 1.5),
            ),
        )

        if response.status_code != 200:
            raise RuntimeError(f"LLM server error: {response.text}")

        msg = response.json()["choices"][0]["message"]
        content = self._extract_content(msg)
        meal_data = json.loads(
            self._fix_json(self._extract_json(content, prefer_object=True))
        )

        return GeneratedMeal(
            title=meal_data.get("title", "Alternative Meal"),
            description=meal_data.get("description", ""),
            cuisine_type=meal_data.get(
                "cuisine_type", meal_dict.get("cuisine_type") or "General"
            ),
            meal_type=constraints.get("meal_type", "lunch"),
            ingredients=meal_data.get("ingredients", []),
            instructions=meal_data.get("instructions", ""),
            prep_time_minutes=meal_data.get("prep_time_minutes", 30),
            servings=meal_data.get("servings", 2),
            source_url=None,
        )

    def get_health_status(self) -> dict[str, Any]:
        """Check LLM server health with API key validation."""
        try:
            headers = {}
            if self.api_key:
                # LlamaCPP server uses x-api-key header (not Authorization Bearer)
                headers["x-api-key"] = self.api_key

            # Use synchronous client for health check (short timeout)
            with httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(10.0),
                headers=headers,
            ) as client:
                # Phase 1: Check server is up via /v1/models (no auth required)
                models_response = client.get("/v1/models")
                if models_response.status_code != 200:
                    return {
                        "provider": self.provider_name.value,
                        "status": "unhealthy",
                        "model": self.model_name,
                        "error": f"Server not responding: /v1/models returned {models_response.status_code}",
                    }

                # Phase 2: Validate API key with minimal chat completion request
                auth_check_response = client.post(
                    "/v1/chat/completions",
                    json={
                        "model": self.model_name,
                        "messages": [
                            {
                                "role": "user",
                                "content": "ping",
                            }
                        ],
                        "max_tokens": 5,
                    },
                )

                # Check for auth errors (401) or other failures
                if auth_check_response.status_code == 401:
                    return {
                        "provider": self.provider_name.value,
                        "status": "unhealthy",
                        "model": self.model_name,
                        "error": "Authentication failed: invalid API key",
                    }

                if auth_check_response.status_code != 200:
                    # Some error occurred (could be model issue, server error, etc.)
                    return {
                        "provider": self.provider_name.value,
                        "status": "unhealthy",
                        "model": self.model_name,
                        "error": f"Chat endpoint error: {auth_check_response.status_code}",
                    }

            endpoint = (
                self.base_url.replace("/v1", "")
                if self.base_url.endswith("/v1")
                else self.base_url
            )

            return {
                "provider": self.provider_name.value,
                "status": "healthy",
                "model": self.model_name,
                "endpoint": endpoint,
            }
        except httpx.TimeoutException:
            return {
                "provider": self.provider_name.value,
                "status": "unhealthy",
                "error": "Connection timed out",
            }
        except httpx.ConnectError:
            return {
                "provider": self.provider_name.value,
                "status": "unhealthy",
                "error": "Connection refused",
            }
        except Exception as e:
            return {
                "provider": self.provider_name.value,
                "status": "unhealthy",
                "error": f"Health check failed: {e}",
            }

    # -----------------------------------------------------------------------------
    # Helper Methods
    # -----------------------------------------------------------------------------

    def _build_title_prompt(
        self, user_prefs: dict[str, Any], mods: dict[str, Any]
    ) -> str:
        """Build prompt for meal title generation."""
        leftovers_count = int(mods.get("leftovers_count", 0))
        favorites_count = int(mods.get("favorites_count", 0))
        favorite_meal_titles: list[str] = mods.get("favorite_meal_titles", []) or []
        modifier_texts: list[str] = mods.get("modifier_texts", []) or []
        diet = user_prefs.get("dietary_restrictions", [])
        cuisine_prefs = user_prefs.get("cuisine_preferences", [])

        # 14 slots total; leftover slots reuse an existing meal title
        unique_count = max(1, 14 - leftovers_count)

        # ── Section 1: hard constraints (numbered so the model treats them as a checklist) ──
        constraints: list[str] = []
        n = 1

        if diet:
            constraints.append(
                f"{n}. DIETARY: Every single meal MUST be {', '.join(diet)}. No exceptions."
            )
            n += 1

        if modifier_texts:
            for text in modifier_texts:
                constraints.append(f"{n}. RULE: {text}")
                n += 1

        if leftovers_count > 0:
            constraints.append(
                f"{n}. LEFTOVERS: Exactly {leftovers_count} of the 14 slots must be a leftover "
                f"of a meal that appears earlier in the same week. "
                f"For those slots set is_leftover=true and copy the earlier meal's title exactly. "
                f"Good example: Monday dinner → Tuesday lunch leftover."
            )
            n += 1

        if favorites_count > 0:
            if favorite_meal_titles:
                titles_str = ", ".join(f'"{t}"' for t in favorite_meal_titles[:favorites_count])
                constraints.append(
                    f"{n}. FAVOURITES: MUST include exactly {favorites_count} of the user's saved "
                    f"favourite meal(s). Use these exact titles (pick {favorites_count}): {titles_str}."
                )
            else:
                constraints.append(
                    f"{n}. FAVOURITES: Include exactly {favorites_count} crowd-pleasing family favourite meal(s)."
                )
            n += 1

        if cuisine_prefs:
            constraints.append(
                f"{n}. CUISINE PREFERENCE: Favour {', '.join(cuisine_prefs)} cuisines."
            )
            n += 1

        constraints.append(
            f"{n}. VARIETY: Use {unique_count} distinct meal titles. "
            "Mix proteins (chicken, beef, fish, pork, lamb, eggs, tofu, legumes), "
            "cooking methods (grilled, baked, stir-fried, slow-cooked, soup, salad, roasted), "
            "and world cuisines (Italian, Asian, Mexican, Indian, Middle-Eastern, French, American, etc.). "
            "Do NOT repeat the same protein or cuisine on consecutive days. "
            "Use specific dish names (e.g. 'Shakshuka' not 'Egg Dish', 'Pho Bo' not 'Noodle Soup')."
        )

        # ── Section 2: output format ──
        slots_line = (
            "Monday-lunch, Monday-dinner, Tuesday-lunch, Tuesday-dinner, "
            "Wednesday-lunch, Wednesday-dinner, Thursday-lunch, Thursday-dinner, "
            "Friday-lunch, Friday-dinner, Saturday-lunch, Saturday-dinner, "
            "Sunday-lunch, Sunday-dinner"
        )

        parts = [
            "Plan a week of meals and return the result as a JSON array.",
            "",
            "=== MANDATORY CONSTRAINTS (apply ALL of them) ===",
        ]
        parts.extend(constraints)
        parts += [
            "",
            "=== OUTPUT FORMAT ===",
            "Return a JSON array of EXACTLY 14 objects, one per slot in this order:",
            slots_line,
            "",
            "Each object must have these fields:",
            '{"day_of_week":"Monday","slot":"lunch","title":"Specific Dish Name","description":"1-2 sentence description of the dish","cuisine_type":"Italian","is_leftover":false}',
            "",
            "Output the JSON array only. No markdown fences, no explanation, no text before or after the array.",
        ]

        return "\n".join(parts)

    def _build_reroll_prompt(
        self, meal_dict: dict[str, Any], constraints: dict[str, Any]
    ) -> str:
        """Build prompt for meal rerolling."""
        parts = [
            "Generate a completely different recipe.",
            f"Type: {constraints.get('meal_type', 'lunch')}",
        ]
        if cuisine := constraints.get("cuisine_preference"):
            parts.append(f"Cuisine: {cuisine}")
        for r in constraints.get("dietary_restrictions", []):
            parts.append(f"Dietary: {r}")

        title = meal_dict.get("title", "previous")
        parts.extend(
            [
                f"\nOriginal was '{title}'. Make it DIFFERENT.",
                'Return JSON: {"title": "...", "cuisine_type": "...", "ingredients": ["..."], "instructions": "..."}}',
            ]
        )

        return "\n".join(parts)

    async def _ground_titles_with_mcp(
        self,
        title_data: list[MealTitleData],
        user_prefs: dict[str, Any],
    ) -> WeeklyMealPlan:
        """Ground meal titles with MCP search for real recipes."""
        mcp = self._init_mcp()

        # Verify MCP is reachable with a quick test search
        try:
            await asyncio.wait_for(mcp.search("test", count=1), timeout=10.0)
        except Exception as e:
            logger.warning(f"MCP connection failed: {e}, falling back to local LLM")
            return await self._generate_full_recipes(title_data, user_prefs)
        slots: WeeklyMealPlan = []

        for entry in title_data:
            if entry.is_leftover:
                slots.append(
                    {
                        "day_of_week": entry.day_of_week,
                        "slot": entry.slot,
                        "meal": GeneratedMeal(
                            title=entry.title,
                            description="Leftover from previous meal",
                            cuisine_type=entry.cuisine_type or "General",
                            meal_type=entry.slot,  # type: ignore
                            ingredients=["See previous recipe"],
                            instructions="Reheat from previous meal.",
                            prep_time_minutes=5,
                            servings=2,
                            source_url=None,
                        ),
                    }
                )
                continue

            try:
                results = await mcp.search_recipes(
                    f"best {entry.title} recipe", max_results=3
                )

                if results:
                    slots.append(
                        {
                            "day_of_week": entry.day_of_week,
                            "slot": entry.slot,
                            "meal": self._convert_mcp_result(results[0], entry.slot),  # type: ignore
                        }
                    )
                else:
                    slots.append(
                        {
                            "day_of_week": entry.day_of_week,
                            "slot": entry.slot,
                            "meal": self._create_fallback_meal(entry),
                        }
                    )
            except Exception as e:
                logger.warning(f"Grounding failed for '{entry.title}': {e}")
                slots.append(
                    {
                        "day_of_week": entry.day_of_week,
                        "slot": entry.slot,
                        "meal": self._create_fallback_meal(entry),
                    }
                )

        return slots

    async def _generate_full_recipes(
        self,
        title_data: list[MealTitleData],
        user_prefs: dict[str, Any],
    ) -> WeeklyMealPlan:
        """Generate full recipes using local LLM (fallback when MCP disabled)."""
        slots: WeeklyMealPlan = []

        for entry in title_data:
            response = await self.client.post(
                "/v1/chat/completions",
                json={
                    "model": self.model_name,
                    "messages": [
                        {
                            "role": "system",
                            "content": f"Generate full recipe for '{entry.title}'. Return ONLY JSON with ingredients[], instructions, prep_time_minutes, servings. No markdown.",
                        },
                        {
                            "role": "user",
                            "content": "Provide complete recipe including ingredient list and step-by-step cooking instructions.",
                        },
                    ],
                    "max_tokens": self.max_tokens
                    if self.max_tokens is not None
                    else self._UNLIMITED_TOKENS,
                    "temperature": self.temperature,
                },
            )

            msg = response.json()["choices"][0]["message"]
            content = self._extract_content(msg)
            meal_dict = json.loads(
                self._fix_json(self._extract_json(content, prefer_object=True))
            )

            slots.append(
                {
                    "day_of_week": entry.day_of_week,
                    "slot": entry.slot,
                    "meal": GeneratedMeal(
                        title=entry.title,
                        description=meal_dict.get("description", ""),
                        cuisine_type=entry.cuisine_type
                        or meal_dict.get("cuisine_type", "General"),
                        meal_type=entry.slot,  # type: ignore
                        ingredients=meal_dict.get("ingredients", []),
                        instructions=meal_dict.get("instructions", ""),
                        prep_time_minutes=meal_dict.get("prep_time_minutes", 30),
                        servings=meal_dict.get("servings", 2),
                        source_url=None,
                    ),
                }
            )

        return slots

    def _parse_title_response(self, content: str) -> list[MealTitleData]:
        """Parse meal titles from LLM response. Raises on any failure."""
        try:
            extracted_json = self._extract_json(content)
            fixed_json = self._fix_json(extracted_json)
            data = json.loads(fixed_json)
        except json.JSONDecodeError as e:
            logger.error(f"LLM returned unparseable JSON: {e}")
            logger.error(
                f"=== FULL RAW CONTENT ({len(content)} chars) ===\n{content}\n=== END RAW CONTENT ==="
            )
            # The server DID respond — the problem is the model's output format,
            # not connectivity.  Give the user actionable advice.
            raise RuntimeError(
                f"AI responded but returned invalid JSON (not a meal plan). "
                f"This usually means the model is outputting chain-of-thought text "
                f"instead of pure JSON. Try: (1) increase max_tokens in AI Settings, "
                f"(2) switch to a different model, or (3) lower the temperature. "
                f"Parse error: {e}"
            ) from e

        if isinstance(data, dict):
            # Many models wrap the array in an object like {"meals": [...]} or {"plan": [...]}
            # Try to extract the array from common wrapper keys
            for key in ("meals", "plan", "meal_plan", "week", "data", "items"):
                if key in data and isinstance(data[key], list):
                    data = data[key]
                    break
            else:
                # Try the first value that is a list
                for val in data.values():
                    if isinstance(val, list):
                        data = val
                        break

        if not isinstance(data, list):
            raise RuntimeError(
                f"AI returned a {type(data).__name__} instead of a JSON array. "
                f"The model responded but wrapped its output unexpectedly. "
                f"Try a different model or lower the temperature."
            )

        if len(data) == 0:
            raise RuntimeError(
                "AI returned an empty array — no meals were generated. "
                "The model responded but produced no meal data. "
                "Try increasing max_tokens or switching models."
            )

        titles: list[MealTitleData] = []
        for item in data[:14]:
            titles.append(
                MealTitleData(
                    day_of_week=item.get("day_of_week", "Monday"),
                    slot=item.get("slot", "lunch"),  # type: ignore
                    title=item.get("title", "Untitled"),
                    cuisine_type=item.get("cuisine_type"),
                    description=item.get("description"),
                    is_leftover=bool(item.get("is_leftover", False)),
                )
            )

        if len(titles) < 14:
            logger.warning(
                f"AI only generated {len(titles)} of 14 required meal slots. "
                f"Padding remaining slots with placeholder meals."
            )
            # Pad with placeholder meals instead of failing entirely
            days = [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ]
            slots_order = ["lunch", "dinner"]
            all_slots = [(d, s) for d in days for s in slots_order]
            existing = {(t.day_of_week, t.slot) for t in titles}
            for day, slot in all_slots:
                if len(titles) >= 14:
                    break
                if (day, slot) not in existing:
                    titles.append(
                        MealTitleData(
                            day_of_week=day,
                            slot=slot,
                            title=f"Chef's Choice ({slot.title()})",
                            cuisine_type="General",
                            description=f"A delicious {slot} meal",
                            is_leftover=False,
                        )
                    )

        logger.info(f"Parsed {len(titles)} meal titles successfully from LLM response")
        return titles

    def _convert_mcp_result(
        self, result: RecipeSearchResult, meal_type: str
    ) -> GeneratedMeal:
        """Convert MCP search result to GeneratedMeal."""
        return GeneratedMeal(
            title=result.title,
            description=result.description,
            cuisine_type=self._infer_cuisine(result.source_url),
            meal_type=meal_type,  # type: ignore
            ingredients=result.ingredients,
            instructions=result.instructions,
            prep_time_minutes=result.prep_time_minutes or 30,
            servings=result.servings or 2,
            source_url=result.source_url,
        )

    def _create_fallback_meal(self, entry: MealTitleData) -> GeneratedMeal:
        """Create AI-generated fallback meal when MCP search fails."""
        return GeneratedMeal(
            title=entry.title,
            description=f"AI-generated {entry.slot}",  # type: ignore
            cuisine_type=entry.cuisine_type or "General",
            meal_type=entry.slot,  # type: ignore
            ingredients=["See instructions"],
            instructions=f"Prepare {entry.title} according to standard method.",
            prep_time_minutes=30,
            servings=2,
            source_url=None,
        )

    @staticmethod
    def _infer_cuisine(source_url: str) -> str:
        """Infer cuisine type from source URL."""
        url_lower = source_url.lower()

        if "italian" in url_lower or "pasta" in url_lower:
            return "Italian"
        elif "mexican" in url_lower or "taco" in url_lower:
            return "Mexican"
        elif "thai" in url_lower or "asian" in url_lower:
            return "Asian"
        elif "indian" in url_lower or "curry" in url_lower:
            return "Indian"

        return "General"

    @staticmethod
    def _extract_content(msg: dict[str, Any]) -> str:
        """Return only the post-thinking answer from an LLM message.

        Handles all known output patterns from thinking models:

          A) Server split fields: ``reasoning_content`` has thinking,
             ``content`` has the final answer — return ``content`` directly.

          B) Inline ``<think>`` tags: ``<think>…</think>`` then JSON answer —
             strip the tags, return what follows.

          C) Plain prose thinking with no tags: model writes reasoning as
             normal text then outputs JSON at the end. We find the last
             top-level ``[`` or ``{`` in the text and return from there.
             This covers Qwen3 outputs like "Thinking Process:\n\n1. …\n\n[…]".

        We never extract JSON from inside a thinking block.
        """
        content = (msg.get("content") or "").strip()
        reasoning = (msg.get("reasoning_content") or "").strip()

        # Case A: server already separated thinking from answer.
        # Convention varies by model/server version:
        #   - Standard: content=answer, reasoning_content=thinking  → return content
        #   - Inverted:  content=thinking, reasoning_content=answer  → return reasoning
        # Detect which is which: the answer starts with '[' or '{'; thinking starts with prose.
        if content and reasoning:
            content_looks_like_json = content.lstrip() and content.lstrip()[0] in (
                "[",
                "{",
            )
            reasoning_looks_like_json = reasoning.lstrip() and reasoning.lstrip()[
                0
            ] in ("[", "{")
            if reasoning_looks_like_json and not content_looks_like_json:
                return reasoning  # inverted: reasoning_content holds the JSON answer
            return content  # standard: content holds the answer

        # Work with whichever field has data.
        raw = content or reasoning
        if not raw:
            return ""

        # Case B: strip explicit <think>…</think> blocks.
        after_think = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()

        # If stripping produced something that starts with JSON, we're done.
        if after_think and after_think[0] in ("[", "{"):
            return after_think

        # Case C: plain-prose thinking with no tags (e.g. "Thinking Process:\n…").
        # The JSON answer always appears after all the thinking text.
        # Strategy 1: find the last occurrence of a top-level '[' that begins a
        # JSON array spanning multiple lines (i.e. has a matching ']' later).
        import json as _json

        # Try to find a JSON array anywhere in the text using rfind
        last_bracket = raw.rfind("\n[")
        if last_bracket != -1:
            candidate = raw[last_bracket:].strip()
            try:
                _json.loads(candidate)
                return candidate
            except _json.JSONDecodeError:
                pass  # not valid JSON at that position — keep looking

        # Strategy 2: scan lines from the end for a line starting with '[' or '{'
        lines = raw.splitlines()
        for idx in range(len(lines) - 1, -1, -1):
            stripped_line = lines[idx].strip()
            if stripped_line and stripped_line[0] in ("[", "{"):
                candidate = "\n".join(lines[idx:]).strip()
                # Quick sanity check: must contain at least one JSON-like key
                if '"day_of_week"' in candidate or '"title"' in candidate:
                    return candidate

        # Nothing useful found — return whatever we have after stripping think tags.
        return after_think

    @staticmethod
    def _extract_json(text: str, prefer_object: bool = False) -> str:
        """Extract a JSON array or object from already-cleaned response text.

        Expects text that has already had thinking blocks removed by
        ``_extract_content``.  Does NOT strip <think> tags itself — if any
        remain that is a bug in the caller.

        Args:
            text: Clean LLM output (no thinking blocks).
            prefer_object: When True try ``{…}`` before ``[…]``.  Use for
                           single-recipe calls that expect a JSON object.
        """
        if not text:
            return text

        # Strip markdown code fences if present
        fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if fence:
            text = fence.group(1).strip()

        # Find the outermost matching bracket pair using a depth counter that
        # correctly handles nested structures and quoted strings.
        pairs = (("{", "}"), ("[", "]")) if prefer_object else (("[", "]"), ("{", "}"))
        for open_ch, close_ch in pairs:
            start = text.find(open_ch)
            if start == -1:
                continue
            depth = 0
            in_string = False
            escape_next = False
            for i, ch in enumerate(text[start:], start):
                if escape_next:
                    escape_next = False
                    continue
                if ch == "\\" and in_string:
                    escape_next = True
                    continue
                if ch == '"':
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
                    if depth == 0:
                        return text[start : i + 1].strip()
            # Depth never reached 0 — JSON was truncated; return what we have
            return text[start:].strip()

        return text

    @staticmethod
    def _fix_json(json_str: str) -> str:
        """Fix common JSON errors from LLM output."""
        # Remove trailing comma before closing braces/brackets
        json_str = re.sub(r",\s*}", "}", json_str)
        json_str = re.sub(r",\s*]", "]", json_str)

        # Handle multi-line strings by joining them with \n escape sequences
        lines = json_str.split("\n")
        if len(lines) == 1:
            return json_str.strip()

        fixed_lines = []
        i = 0

        while i < len(lines):
            line = lines[i].rstrip()
            stripped = line.strip()

            # Skip empty lines, structural chars
            if not stripped or stripped in ["{", "}", "[", "]", ","]:
                fixed_lines.append(line)
                i += 1
                continue

            # Check if this is a key-value pair (starts with quoted key pattern)
            is_key_value = stripped.startswith('"') and '":' in stripped

            if not is_key_value:
                # This line doesn't start a field - might be continuation of previous string
                if fixed_lines:
                    prev_stripped = fixed_lines[-1].strip()
                    # Check if previous line was an unterminated string value (odd quotes)
                    simple_open_quotes = LlamaCppAIProvider._count_unescaped_quotes(
                        prev_stripped
                    )
                    current_quotes = LlamaCppAIProvider._count_unescaped_quotes(
                        stripped
                    )

                    # Previous had unbalanced quotes -> string continues here
                    if simple_open_quotes % 2 == 1:
                        this_content = stripped
                        if this_content.endswith('"'):
                            # This line ENDS the string - preserve closing quote, escape others
                            this_escaped = LlamaCppAIProvider._escape_internal_quotes(
                                this_content
                            )
                        else:
                            # More continuation - escape all quotes temporarily
                            this_escaped = this_content.replace('"', '\\"').replace(
                                "\t", "    "
                            )
                        combined = fixed_lines.pop().rstrip() + "\\n" + this_escaped
                        fixed_lines.append(combined)
                        i += 1
                        continue

            fixed_lines.append(line)
            i += 1

        return "\n".join(fixed_lines).strip()

    @staticmethod
    def _count_unescaped_quotes(text: str) -> int:
        """Count unescaped quote characters."""
        count = 0
        for j, c in enumerate(text):
            if c == '"' and (j == 0 or text[j - 1] != "\\"):
                count += 1
        return count

    @staticmethod
    def _escape_internal_quotes(text: str) -> str:
        """Escape quotes EXCEPT the final closing quote."""
        if not text.endswith('"'):
            return text.replace('"', '\\"').replace("\t", "    ")

        # Remove trailing quote, escape remaining, add it back
        without_close = text[:-1]
        escaped = without_close.replace('"', '\\"').replace("\t", "    ")
        return escaped + '"'
