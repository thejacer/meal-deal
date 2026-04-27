"""AI Meal Planner Service - Orchestrates AI-powered meal generation."""

from __future__ import annotations

import asyncio
import json
import logging
import random
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, List, Optional

if TYPE_CHECKING:
    pass

from sqlmodel import Session, select

from app.core.ai.base import MealTitleData, get_ai_provider
from app.models.favorite import Favorite
from app.models.ai_provider import (
    AIJobStatus,
    AIProvider,
    AITask,
    MealReroll,
    UserAIConfig,
)
from app.models.share import Share
from app.models.meal import (
    Meal,
    STATUS_APPROVED,
    STATUS_DRAFT,
    STATUS_COMPLETED,
    STATUS_PROCESSING,
)
from app.models.week_plan import (
    DayOfWeek,
    MealSlot,
    WeekPlan,
    WeekPlanMeal,
)

logger = logging.getLogger(__name__)


class AIMealPlannerError(Exception):
    """Base exception for AI meal planner errors."""

    pass


class AIProviderNotConfiguredError(AIMealPlannerError):
    """Raised when the selected AI provider is not configured."""

    def __init__(self, provider: AIProvider):
        self.provider = provider
        super().__init__(f"AI provider '{provider.value}' has no API key configured")


class UserAIConfigNotFoundError(AIMealPlannerError):
    """Raised when user does not have AI configuration."""

    def __init__(self, user_id: int):
        self.user_id = user_id
        super().__init__(f"AI configuration not found for user {user_id}")


class AITaskTimeoutError(AIMealPlannerError):
    """Raised when an AI task exceeds its timeout period."""

    def __init__(self, task_id: int, timeout_seconds: int = 600):
        self.task_id = task_id
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"Task {task_id} exceeded timeout of {timeout_seconds} seconds"
        )


class WeekPlanAlreadyExistsError(AIMealPlannerError):
    """Raised when trying to commit a plan but one already exists for this week."""

    def __init__(self, existing_week_plan_id: int):
        self.week_plan_id = existing_week_plan_id
        super().__init__(
            f"A week plan already exists for this week (ID: {existing_week_plan_id})"
        )


class WeeklyPlanGenerationResult:
    """Container for weekly plan generation results."""

    def __init__(
        self, week_plan: WeekPlan, meals: List[Meal], task: Optional[AITask] = None
    ):
        self.week_plan = week_plan
        self.meals = meals
        self.task = task


class AIMealPlannerService:
    """Service for AI-powered meal planning generation.

    Orchestrates the full pipeline from user preferences to database storage,
    supporting multiple AI providers, scheduled generation, and rerolls.
    """

    def __init__(self, session: Session) -> None:
        """Initialize service with database session."""
        self.session = session

    # -------------------------------------------------------------------------
    # User Configuration Methods
    # -------------------------------------------------------------------------

    def get_user_ai_config(self, user_id: int) -> Optional[UserAIConfig]:
        """Get a user's AI configuration."""
        statement = select(UserAIConfig).where(UserAIConfig.user_id == user_id)
        return self.session.exec(statement).first()

    def update_user_ai_config(self, user_id: int, config_data: dict) -> UserAIConfig:
        """Create or update a user's AI configuration."""
        statement = select(UserAIConfig).where(UserAIConfig.user_id == user_id)
        existing_config = self.session.exec(statement).first()

        defaults: dict[str, Any] = {
            "preferred_provider": "llamacpp",
            "openai_model": "gpt-4o-mini",
            "gemini_model": "gemini-1.5-flash",
            "openrouter_model": "google/gemini-2.0-flash-exp:free",
            "llama_cpp_model": "Qwen3.5-122B-A10B-UD-Q3_K_XL-00001-of-00003.gguf",
            "llama_cpp_url": "http://192.168.1.198:8085",
            "llama_cpp_api_key": "key",
            "llama_cpp_use_mcp_search": True,
            "temperature": 0.7,
            "max_tokens": -1,
            # Auto-generation defaults
            "auto_generation_enabled": False,
            "auto_gen_leftovers_count": 2,
            "auto_gen_favorites_count": 1,
            "auto_gen_auto_approve": True,
        }

        merged_data = {
            **defaults,
            **{k: v for k, v in config_data.items() if v != "********"},
        }

        if existing_config:
            for key, value in merged_data.items():
                if hasattr(existing_config, key) and key not in ("user_id", "id"):
                    setattr(existing_config, key, value)
            self.session.add(existing_config)
            self.session.commit()
            self.session.refresh(existing_config)
            return existing_config

        config = UserAIConfig(user_id=user_id, **merged_data)
        self.session.add(config)
        self.session.commit()
        self.session.refresh(config)
        return config

    def _ensure_ai_config_exists(self, user_id: int) -> None:
        """Create a default AI config row if none exists for the given user."""
        config = self.get_user_ai_config(user_id)
        if not config:
            defaults: dict[str, Any] = {
                "preferred_provider": "llamacpp",
                "openai_model": "gpt-4o-mini",
                "gemini_model": "gemini-1.5-flash",
                "openrouter_model": "google/gemini-2.0-flash-exp:free",
                "llama_cpp_model": "Qwen3.5-122B-A10B-UD-Q3_K_XL-00001-of-00003.gguf",
                "llama_cpp_url": "http://192.168.1.198:8085",
                "llama_cpp_api_key": "key",
                "llama_cpp_use_mcp_search": True,
                "temperature": 0.7,
                "max_tokens": -1,
                "auto_generation_enabled": False,
                "auto_gen_leftovers_count": 2,
                "auto_gen_favorites_count": 1,
                "auto_gen_auto_approve": True,
            }
            config = UserAIConfig(user_id=user_id, **defaults)
            self.session.add(config)
            self.session.commit()
            self.session.refresh(config)

    def _get_provider_config(self, user_config: UserAIConfig) -> dict[str, Any]:
        """Build provider config dictionary from user AI config."""
        provider = user_config.preferred_provider

        if provider == AIProvider.OPENAI:
            return {
                "api_key": user_config.openai_api_key,
                "model": user_config.openai_model,
                "temperature": user_config.temperature,
                "max_tokens": user_config.max_tokens,
            }
        elif provider == AIProvider.GEMINI:
            return {
                "api_key": user_config.gemini_api_key,
                "model": user_config.gemini_model,
                "temperature": user_config.temperature,
                "max_tokens": user_config.max_tokens,
            }
        elif provider == AIProvider.OPENROUTER:
            return {
                "api_key": user_config.openrouter_api_key,
                "model": user_config.openrouter_model,
                "temperature": user_config.temperature,
                "max_tokens": user_config.max_tokens,
            }
        elif provider == AIProvider.LLAMACPP:
            return {
                "base_url": user_config.llama_cpp_url,
                "model": user_config.llama_cpp_model,
                "temperature": user_config.temperature,
                "max_tokens": user_config.max_tokens,
                "api_key": user_config.llama_cpp_api_key,
                "use_mcp_search": user_config.llama_cpp_use_mcp_search,
            }

        raise ValueError(f"Unsupported provider: {provider}")

    def check_provider_health(self, user_id: int) -> dict[str, Any]:
        """Check health status of configured AI provider."""
        config = self.get_user_ai_config(user_id)

        if not config:
            return {
                "healthy": False,
                "error": "No AI configuration found",
                "provider": None,
            }

        try:
            provider_cfg = self._get_provider_config(config)
            provider = get_ai_provider(config.preferred_provider, provider_cfg)
            status = provider.get_health_status()

            is_healthy = status.get("status") == "healthy"
            return {
                "healthy": is_healthy,
                "provider": config.preferred_provider.value,
                "model": status.get("model"),
                "details": status,
            }
        except Exception as e:
            logger.error(f"Health check failed for user {user_id}: {e}")
            return {
                "healthy": False,
                "provider": config.preferred_provider.value,
                "error": str(e),
            }

    # -------------------------------------------------------------------------
    # Weekly Plan Generation
    # -------------------------------------------------------------------------

    async def generate_weekly_plan(
        self,
        user_id: int,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preferences: Optional[List[str]] = None,
        include_leftovers: bool = False,
        leftovers_frequency: Optional[int] = None,
        is_scheduled: bool = False,
        task_id: Optional[int] = None,
    ) -> WeeklyPlanGenerationResult:
        """Generate a weekly meal plan using AI."""
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)

        user_prefs = {
            "dietary_restrictions": dietary_restrictions or [],
            "cuisine_preferences": cuisine_preferences or [],
        }

        modifiers = {
            "include_leftovers": include_leftovers,
            "leftovers_frequency_days": leftovers_frequency,
        }

        weekly_plan_data = await provider.generate_weekly_meal_plan(
            user_preferences=user_prefs,
            modifiers=modifiers,
        )

        # Compute the Monday of the current calendar week
        today = date.today()
        this_week_start = today - timedelta(days=today.weekday())

        # Enforce one plan per week: delete any existing plan for this user+week
        existing_plan_for_week = self.session.exec(
            select(WeekPlan).where(
                WeekPlan.user_id == user_id,
                WeekPlan.week_start == this_week_start,
            )
        ).first()
        if existing_plan_for_week and existing_plan_for_week.id:
            logger.info(
                "Replacing existing week plan %d for user %d (week %s)",
                existing_plan_for_week.id,
                user_id,
                this_week_start,
            )
            self._delete_week_plan_and_meals(existing_plan_for_week.id)

        # Create WeekPlan record
        week_name = f"Meal Plan - {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        if is_scheduled:
            week_name += " (Auto-generated)"

        week_plan = WeekPlan(
            user_id=user_id,
            name=week_name,
            modifiers_snapshot=json.dumps(modifiers),
            week_start=this_week_start,
        )
        self.session.add(week_plan)
        self.session.flush()

        generated_meals: List[Meal] = []
        days_data = weekly_plan_data

        for day_name, meals_data in days_data.items():
            if not meals_data:
                continue

            slot_idx = 0
            week_id = week_plan.id or 0

            if isinstance(meals_data, list):
                for meal_entry in meals_data:
                    if not meal_entry:
                        continue

                    meal = self._create_meal_from_ai(user_id, meal_entry, week_id)
                    day_of_week = self._get_day_of_week(day_name)
                    slot = MealSlot.LUNCH if slot_idx == 0 else MealSlot.DINNER

                    wpm = WeekPlanMeal(
                        week_plan_id=week_id,
                        meal_id=meal.id,
                        day_of_week=day_of_week,
                        slot=slot,
                    )
                    self.session.add(wpm)
                    generated_meals.append(meal)
                    slot_idx += 1

            elif isinstance(meals_data, dict):
                for slot_name in ["lunch", "dinner"]:
                    if slot_name not in meals_data:
                        continue
                    meal_entry = meals_data[slot_name]
                    if not meal_entry:
                        continue

                    meal = self._create_meal_from_ai(user_id, meal_entry, week_id)
                    day_of_week = self._get_day_of_week(day_name)
                    slot = MealSlot(slot_name)

                    wpm = WeekPlanMeal(
                        week_plan_id=week_id,
                        meal_id=meal.id,
                        day_of_week=day_of_week,
                        slot=slot,
                    )
                    self.session.add(wpm)
                    generated_meals.append(meal)

        self.session.commit()

        if task_id:
            ai_task = self.session.get(AITask, task_id)
            if ai_task and ai_task.status == AIJobStatus.PROCESSING:
                ai_task.status = AIJobStatus.COMPLETED
                ai_task.result_week_plan_id = week_plan.id
                ai_task.completed_at = datetime.now(timezone.utc)
                ai_task.provider_used = config.preferred_provider
                self.session.add(ai_task)
                self.session.commit()

        updated_task = self.session.get(AITask, task_id) if task_id else None

        return WeeklyPlanGenerationResult(
            week_plan=week_plan, meals=generated_meals, task=updated_task
        )

    async def generate_weekly_plan_titles_only(
        self,
        user_id: int,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preferences: Optional[List[str]] = None,
        include_leftovers: bool = False,
        leftovers_frequency: Optional[int] = None,
        leftovers_count: int = 0,
        favorites_count: int = 0,
        modifier_texts: Optional[List[str]] = None,
    ) -> dict:
        """Generate weekly plan with meal titles only (no recipe details).

        This is a fast operation that generates meal titles for each day/slot,
        then saves them as draft meals. The user can later approve individual
        slots to fill in full recipe details using MCP search.

        Returns dict with week_plan and list of draft meal info.
        """
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)
        # Stash on self so callers can read _last_raw_response from the right instance
        self._last_provider = provider

        user_prefs = {
            "dietary_restrictions": dietary_restrictions or [],
            "cuisine_preferences": cuisine_preferences or [],
        }

        # Fetch the user's completed favourite meals to place directly in the plan.
        # Favourites are pulled whole from the DB and auto-approved; the AI only
        # fills the remaining slots.
        fav_meals_to_place: List[Meal] = []
        if favorites_count > 0:
            fav_rows = self.session.exec(
                select(Favorite, Meal)
                .join(Meal, Meal.id == Favorite.meal_id)
                .where(Favorite.user_id == user_id)
                .where(Meal.status == STATUS_COMPLETED)
            ).all()
            completed_favs = [meal for _, meal in fav_rows if meal.id]
            random.shuffle(completed_favs)
            fav_meals_to_place = completed_favs[:favorites_count]

        modifiers = {
            "include_leftovers": include_leftovers,
            "leftovers_frequency_days": leftovers_frequency,
            "leftovers_count": leftovers_count,
            # Pass 0 so the AI doesn't try to generate favourite slots —
            # we inject the actual recipes ourselves after generation.
            "favorites_count": 0,
            "modifier_texts": modifier_texts or [],
        }

        # Pre-assign favourites to specific (day, slot) pairs BEFORE calling the AI.
        # This guarantees the favourite occupies a known, consistent slot so the
        # AI can fill the remaining slots without any post-hoc index juggling.
        _ALL_DAYS = [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
        all_pairs: List[tuple[str, str]] = [
            (day, slot) for day in _ALL_DAYS for slot in ("lunch", "dinner")
        ]
        shuffled_pairs = list(all_pairs)
        random.shuffle(shuffled_pairs)
        fav_pair_to_meal: dict[tuple[str, str], Meal] = {}
        for fav_meal, pair in zip(fav_meals_to_place, shuffled_pairs):
            fav_pair_to_meal[pair] = fav_meal
        fav_pairs: set[tuple[str, str]] = set(fav_pair_to_meal.keys())

        title_data_list = await provider.generate_meal_titles(  # type: ignore[arg-type]
            user_preferences=user_prefs,
            modifiers=modifiers,
        )

        # Build a (day, slot) → MealTitleData map from AI output (first occurrence wins).
        ai_title_map: dict[tuple[str, str], MealTitleData] = {}
        for _td in title_data_list:
            _key = (_td.day_of_week.capitalize(), _td.slot.lower())
            if _key not in ai_title_map:
                ai_title_map[_key] = _td

        # Compute the Monday of the current calendar week
        today = date.today()
        this_week_start = today - timedelta(days=today.weekday())

        # Enforce one plan per week: delete any existing plan for this user+week
        existing_plan_for_week = self.session.exec(
            select(WeekPlan).where(
                WeekPlan.user_id == user_id,
                WeekPlan.week_start == this_week_start,
            )
        ).first()
        if existing_plan_for_week and existing_plan_for_week.id:
            logger.info(
                "Replacing existing week plan %d for user %d (week %s)",
                existing_plan_for_week.id,
                user_id,
                this_week_start,
            )
            self._delete_week_plan_and_meals(existing_plan_for_week.id)

        # Create WeekPlan record (store original favorites_count for reference)
        modifiers_snapshot = {**modifiers, "favorites_count": favorites_count}
        week_name = f"Meal Plan - {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        week_plan = WeekPlan(
            user_id=user_id,
            name=week_name,
            modifiers_snapshot=json.dumps(modifiers_snapshot),
            week_start=this_week_start,
        )
        self.session.add(week_plan)
        self.session.flush()

        draft_meals: List[Meal] = []
        draft_meals_wpm: List[WeekPlanMeal] = []
        week_id = week_plan.id or 0

        # Iterate over all 14 required slots in order. Each slot is either a
        # pre-assigned favourite (no AI generation) or an AI-generated draft meal.
        for day_str, slot_str in all_pairs:
            day_of_week = self._get_day_of_week(day_str)
            slot = MealSlot(slot_str)
            pair = (day_str, slot_str)

            if pair in fav_pair_to_meal:
                # Place the existing completed favourite meal directly.
                fav_meal = fav_pair_to_meal[pair]
                wpm = WeekPlanMeal(
                    week_plan_id=week_id,
                    meal_id=fav_meal.id,
                    day_of_week=day_of_week,
                    slot=slot,
                )
                self.session.add(wpm)
                draft_meals.append(fav_meal)
                draft_meals_wpm.append(wpm)
            else:
                # Use the AI's title for this slot, or a placeholder if the AI
                # missed it (e.g. returned a duplicate that we already consumed).
                title_data = ai_title_map.get(pair)
                if title_data is None:
                    logger.warning(
                        "AI did not return a %s slot for %s — inserting placeholder",
                        slot_str,
                        day_str,
                    )
                    title_data = MealTitleData(
                        day_of_week=day_str,
                        slot=slot_str,
                        title=f"Chef's Special {slot_str.capitalize()}",
                        description=None,
                        cuisine_type=None,
                        is_leftover=False,
                    )
                meal_entry = {
                    "title": title_data.title,
                    "description": title_data.description,
                    "cuisine_type": title_data.cuisine_type,
                    "meal_type": slot_str,  # always use the assigned slot, not AI's value
                    "is_leftover": title_data.is_leftover,
                }
                meal = self._create_draft_meal(
                    user_id, meal_entry, week_id, STATUS_APPROVED
                )
                self.session.flush()
                wpm = WeekPlanMeal(
                    week_plan_id=week_id,
                    meal_id=meal.id,
                    day_of_week=day_of_week,
                    slot=slot,
                )
                self.session.add(wpm)
                draft_meals.append(meal)
                draft_meals_wpm.append(wpm)

        self.session.commit()

        # Link leftover meals to their source by matching titles (first occurrence wins).
        # The AI is instructed to copy the earlier meal's title exactly for leftovers.
        title_to_source_id: dict[str, int] = {}
        for meal in draft_meals:
            if not meal.is_leftover and meal.id and meal.title:
                key = meal.title.strip().lower()
                if key not in title_to_source_id:
                    title_to_source_id[key] = meal.id

        linked = False
        for meal in draft_meals:
            if meal.is_leftover and meal.id and meal.title:
                raw = meal.title.strip().lower()
                for prefix in (
                    "leftover ",
                    "leftovers of ",
                    "leftover: ",
                    "leftovers: ",
                ):
                    if raw.startswith(prefix):
                        raw = raw[len(prefix) :]
                        break
                src_id = title_to_source_id.get(raw)
                if src_id:
                    meal.source_meal_id = src_id
                    self.session.add(meal)
                    linked = True

        if linked:
            self.session.commit()

        draft_meals_data = []

        for meal, wpm in zip(draft_meals, draft_meals_wpm):
            if meal.id is not None:
                day_display = wpm.day_of_week.value.title() if wpm.day_of_week else None
                draft_meals_data.append(
                    {
                        "id": meal.id,
                        "user_id": meal.user_id,
                        "title": meal.title,
                        "description": meal.description,
                        "cuisine_type": meal.cuisine_type,
                        "meal_type": meal.meal_type,
                        "status": meal.status,
                        "day_of_week": day_display,
                        "is_leftover": meal.is_leftover,
                        "source_meal_id": meal.source_meal_id,
                        "created_at": meal.created_at.isoformat()
                        if meal.created_at
                        else None,
                    }
                )

        return {
            "success": True,
            "week_plan": {
                "id": week_plan.id,
                "user_id": week_plan.user_id,
                "name": week_plan.name,
                "modifiers_snapshot": week_plan.modifiers_snapshot,
                "created_at": week_plan.created_at.isoformat()
                if week_plan.created_at
                else None,
            },
            "draft_meals": draft_meals_data,
        }

    async def generate_titles_only_no_db(
        self,
        user_id: int,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preferences: Optional[List[str]] = None,
        include_leftovers: bool = False,
        leftovers_frequency: Optional[int] = None,
        leftovers_count: int = 0,
        favorites_count: int = 0,
        modifier_texts: Optional[List[str]] = None,
    ) -> dict:
        """Generate meal titles via AI without writing anything to the database.

        Returns a dict with 'week_start' (ISO date string) and 'slots' (14-item list).
        Each slot dict contains: day, slot, title, description, cuisine_type,
        is_leftover, is_favorite, favorite_meal_id.

        The caller (background job) stores this in task.raw_response so the user
        can later commit the plan via commit_and_approve_meal().
        """
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)
        self._last_provider = provider

        user_prefs = {
            "dietary_restrictions": dietary_restrictions or [],
            "cuisine_preferences": cuisine_preferences or [],
        }

        # Fetch completed favourite meals to embed in the cached titles list.
        fav_meals_to_place: List[Meal] = []
        if favorites_count > 0:
            fav_rows = self.session.exec(
                select(Favorite, Meal)
                .join(Meal, Meal.id == Favorite.meal_id)
                .where(Favorite.user_id == user_id)
                .where(Meal.status == STATUS_COMPLETED)
            ).all()
            completed_favs = [meal for _, meal in fav_rows if meal.id]
            random.shuffle(completed_favs)
            fav_meals_to_place = completed_favs[:favorites_count]

        modifiers = {
            "include_leftovers": include_leftovers,
            "leftovers_frequency_days": leftovers_frequency,
            "leftovers_count": leftovers_count,
            "favorites_count": 0,  # AI only fills non-favourite slots
            "modifier_texts": modifier_texts or [],
        }

        _ALL_DAYS = [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
        all_pairs: List[tuple[str, str]] = [
            (day, slot) for day in _ALL_DAYS for slot in ("lunch", "dinner")
        ]
        shuffled_pairs = list(all_pairs)
        random.shuffle(shuffled_pairs)
        fav_pair_to_meal: dict[tuple[str, str], Meal] = {}
        for fav_meal, pair in zip(fav_meals_to_place, shuffled_pairs):
            fav_pair_to_meal[pair] = fav_meal

        title_data_list = await provider.generate_meal_titles(  # type: ignore[arg-type]
            user_preferences=user_prefs,
            modifiers=modifiers,
        )

        # Build (day, slot) → MealTitleData map; first occurrence wins on duplicates.
        ai_title_map: dict[tuple[str, str], MealTitleData] = {}
        for _td in title_data_list:
            _key = (_td.day_of_week.capitalize(), _td.slot.lower())
            if _key not in ai_title_map:
                ai_title_map[_key] = _td

        today = date.today()
        week_start = today - timedelta(days=today.weekday())

        slots = []
        for day_str, slot_str in all_pairs:
            pair = (day_str, slot_str)
            if pair in fav_pair_to_meal:
                fav_meal = fav_pair_to_meal[pair]
                slots.append(
                    {
                        "day": day_str,
                        "slot": slot_str,
                        "title": fav_meal.title or "Favourite",
                        "description": fav_meal.description,
                        "cuisine_type": fav_meal.cuisine_type,
                        "is_leftover": False,
                        "is_favorite": True,
                        "favorite_meal_id": fav_meal.id,
                    }
                )
            else:
                title_data = ai_title_map.get(pair)
                if title_data is None:
                    logger.warning(
                        "AI did not return a %s slot for %s — inserting placeholder",
                        slot_str,
                        day_str,
                    )
                    title_data = MealTitleData(
                        day_of_week=day_str,
                        slot=slot_str,
                        title=f"Chef's Special {slot_str.capitalize()}",
                        description=None,
                        cuisine_type=None,
                        is_leftover=False,
                    )
                slots.append(
                    {
                        "day": day_str,
                        "slot": slot_str,
                        "title": title_data.title,
                        "description": title_data.description,
                        "cuisine_type": title_data.cuisine_type,
                        "is_leftover": title_data.is_leftover,
                        "is_favorite": False,
                        "favorite_meal_id": None,
                    }
                )

        return {
            "week_start": week_start.isoformat(),
            "slots": slots,
        }

    def commit_and_approve_meal(
        self,
        user_id: int,
        task_id: int,
        day_of_week: str,
        slot: str,
        use_mcp_search: bool = True,
        week_start_str: Optional[str] = None,
    ) -> dict:
        """Atomically commit a cached plan to the database and queue approval.

        This is the first-approval action under the commit-and-approve architecture.
        The plan is only written to the DB here, ensuring two devices with different
        generated plans cannot both commit — the second caller gets
        WeekPlanAlreadyExistsError (HTTP 409).

        Steps:
        1. Parse titles from task.raw_response.
        2. Check that no week plan exists for the current week (raises
           WeekPlanAlreadyExistsError if one does).
        3. Create WeekPlan + 14 Meal + 14 WeekPlanMeal records.
        4. Link leftover source_meal_ids by title matching.
        5. Mark task.result_week_plan_id with the new plan.
        6. Queue a meal-approval job for the requested day/slot.

        Returns:
            {week_plan_id, meals, approval_task_id, target_meal_id}
        """
        task = self.session.get(AITask, task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.user_id != user_id:
            raise ValueError(f"Access denied to task {task_id}")
        if not task.raw_response:
            raise ValueError(f"Task {task_id} has no cached titles data to commit")

        try:
            titles_data = json.loads(task.raw_response)
        except Exception as exc:
            raise ValueError(
                f"Task {task_id} raw_response is not valid JSON: {exc}"
            ) from exc

        slots_list = titles_data.get("slots", [])
        if not slots_list:
            raise ValueError(f"Task {task_id} has no slot data in cached titles")

        # Determine target week's Monday
        if week_start_str:
            from datetime import datetime as _dt

            try:
                week_start = _dt.fromisoformat(week_start_str).date()
            except (ValueError, TypeError) as e:
                raise ValueError(
                    f"Invalid week_start format: {week_start_str} ({e})"
                ) from None
        else:
            today = date.today()
            week_start = today - timedelta(days=today.weekday())

        # 409 guard: one plan per user per week
        existing = self.session.exec(
            select(WeekPlan).where(
                WeekPlan.user_id == user_id,
                WeekPlan.week_start == week_start,
            )
        ).first()
        if existing:
            raise WeekPlanAlreadyExistsError(existing.id)

        # Create WeekPlan
        week_name = f"Meal Plan - {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
        week_plan = WeekPlan(
            user_id=user_id,
            name=week_name,
            modifiers_snapshot=json.dumps({}),
            week_start=week_start,
        )
        self.session.add(week_plan)
        self.session.flush()
        week_id = week_plan.id or 0

        target_meal_id: Optional[int] = None
        meals_info: list[dict] = []
        ai_meals_created: list[Meal] = []

        for entry in slots_list:
            day_str: str = entry.get("day", "")
            slot_str: str = entry.get("slot", "")
            day_of_week_enum = self._get_day_of_week(day_str)
            meal_slot = MealSlot(slot_str)

            if entry.get("is_favorite") and entry.get("favorite_meal_id"):
                fav_meal_id = entry["favorite_meal_id"]
                fav_meal = self.session.get(Meal, fav_meal_id)
                if fav_meal:
                    wpm = WeekPlanMeal(
                        week_plan_id=week_id,
                        meal_id=fav_meal.id,
                        day_of_week=day_of_week_enum,
                        slot=meal_slot,
                    )
                    self.session.add(wpm)
                    meals_info.append(
                        {
                            "id": fav_meal.id,
                            "user_id": fav_meal.user_id,
                            "day_of_week": day_str,
                            "meal_type": slot_str,
                            "title": fav_meal.title,
                            "description": fav_meal.description,
                            "cuisine_type": fav_meal.cuisine_type,
                            "status": fav_meal.status,
                            "is_leftover": False,
                            "is_favorite": True,
                            "created_at": fav_meal.created_at.isoformat()
                            if fav_meal.created_at
                            else None,
                        }
                    )
                    continue

            # AI-generated draft meal
            meal_entry = {
                "title": entry.get("title"),
                "description": entry.get("description"),
                "cuisine_type": entry.get("cuisine_type"),
                "meal_type": slot_str,
                "is_leftover": entry.get("is_leftover", False),
            }
            meal = self._create_draft_meal(
                user_id, meal_entry, week_id, STATUS_APPROVED
            )
            self.session.flush()

            wpm = WeekPlanMeal(
                week_plan_id=week_id,
                meal_id=meal.id,
                day_of_week=day_of_week_enum,
                slot=meal_slot,
            )
            self.session.add(wpm)
            ai_meals_created.append(meal)

            meals_info.append(
                {
                    "id": meal.id,
                    "user_id": meal.user_id,
                    "day_of_week": day_str,
                    "meal_type": slot_str,
                    "title": meal.title,
                    "description": meal.description,
                    "cuisine_type": meal.cuisine_type,
                    "status": meal.status,
                    "is_leftover": meal.is_leftover,
                    "is_favorite": False,
                    "created_at": meal.created_at.isoformat()
                    if meal.created_at
                    else None,
                }
            )

            if (
                day_str.lower() == day_of_week.lower()
                and slot_str.lower() == slot.lower()
            ):
                target_meal_id = meal.id

        # Link leftover source_meal_id by title matching (same logic as titles-only generation)
        title_to_source_id: dict[str, int] = {}
        for m in ai_meals_created:
            if not m.is_leftover and m.id and m.title:
                key = m.title.strip().lower()
                if key not in title_to_source_id:
                    title_to_source_id[key] = m.id

        for m in ai_meals_created:
            if m.is_leftover and m.id and m.title:
                raw_title = m.title.strip().lower()
                for prefix in (
                    "leftover ",
                    "leftovers of ",
                    "leftover: ",
                    "leftovers: ",
                ):
                    if raw_title.startswith(prefix):
                        raw_title = raw_title[len(prefix) :]
                        break
                src_id = title_to_source_id.get(raw_title)
                if src_id:
                    m.source_meal_id = src_id
                    self.session.add(m)

        self.session.commit()

        # Record the committed week plan on the originating task
        task.result_week_plan_id = week_id
        self.session.add(task)
        self.session.commit()

        if target_meal_id is None:
            raise ValueError(
                f"No AI-generated meal found for {day_of_week}/{slot} in the plan. "
                "That slot may be occupied by a favourite meal."
            )

        # Queue recipe-generation approval for the requested slot
        approval_result = self.queue_meal_approval(
            user_id, target_meal_id, use_mcp_search
        )

        logger.info(
            "Committed plan %d for user %d; queued approval task %d for %s/%s",
            week_id,
            user_id,
            approval_result["task_id"],
            day_of_week,
            slot,
        )

        return {
            "week_plan_id": week_id,
            "meals": meals_info,
            "approval_task_id": approval_result["task_id"],
            "target_meal_id": target_meal_id,
        }

    async def approve_meal_with_details(
        self,
        user_id: int,
        meal_id: int,
        use_mcp_search: bool = True,
    ) -> dict:
        """Approve a draft meal and fill in recipe details using MCP search."""
        meal = self.session.get(Meal, meal_id)
        if not meal:
            raise ValueError(f"Meal {meal_id} not found")
        if meal.user_id != user_id:
            raise ValueError(f"Access denied to meal {meal_id}")
        allowed_statuses = [STATUS_DRAFT, STATUS_APPROVED, STATUS_PROCESSING]
        if meal.status not in allowed_statuses:
            raise ValueError(
                f"Cannot approve meal with status '{meal.status}'. "
                "Only draft, approved, or processing meals can be completed."
            )

        # Leftover shortcut: copy recipe from source meal if it's already completed.
        if meal.is_leftover and meal.source_meal_id:
            source = self.session.get(Meal, meal.source_meal_id)
            if source and source.status == STATUS_COMPLETED:
                meal.instructions = source.instructions
                meal.ingredients_json = source.ingredients_json
                meal.prep_time_minutes = source.prep_time_minutes
                meal.servings = source.servings
                meal.source_url = source.source_url
                meal.description = source.description or meal.description
                meal.status = STATUS_COMPLETED
                meal.approved_at = datetime.now(timezone.utc)
                self.session.add(meal)
                self.session.commit()
                self.session.refresh(meal)
                logger.info(
                    f"Leftover meal {meal_id} approved by copying recipe from source meal {source.id}"
                )
                return {
                    "success": True,
                    "message": "Leftover meal approved (recipe copied from original)",
                    "meal": meal.model_dump(),
                }

        # Library shortcut: if the user already has a completed meal with the same
        # title, copy its recipe directly — no AI or MCP search needed.
        if meal.title:
            existing = self.session.exec(
                select(Meal)
                .where(Meal.user_id == user_id)
                .where(Meal.status == STATUS_COMPLETED)
                .where(Meal.id != meal_id)
                .where(Meal.title == meal.title)
                .limit(1)
            ).first()
            if existing:
                meal.instructions = existing.instructions
                meal.ingredients_json = existing.ingredients_json
                meal.prep_time_minutes = existing.prep_time_minutes
                meal.servings = existing.servings
                meal.source_url = existing.source_url
                meal.description = existing.description or meal.description
                meal.cuisine_type = existing.cuisine_type or meal.cuisine_type
                meal.status = STATUS_COMPLETED
                meal.approved_at = datetime.now(timezone.utc)
                self.session.add(meal)
                self.session.commit()
                self.session.refresh(meal)
                logger.info(
                    "Meal %d approved from library match (existing meal %d: '%s')",
                    meal_id,
                    existing.id,
                    meal.title,
                )
                return {
                    "success": True,
                    "message": "Recipe found in your meals library",
                    "meal": meal.model_dump(),
                }

        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)

        meal_title = meal.title or "Meal"
        meal_type = meal.meal_type or "lunch"

        # Always pass the specific meal title so the AI generates that exact recipe.
        # MCP search is attempted first for grounding; falls back to direct LLM generation.
        modifiers: dict[str, Any] = {
            "meal_title": meal_title,
            "cuisine_preference": meal.cuisine_type or "",
            "dietary_restrictions": [],
        }

        if use_mcp_search:
            try:
                from app.core.mcp.search import MCPBraveSearch

                mcp = MCPBraveSearch()
                search_query = f"{meal_title} recipe ingredients instructions"
                logger.info(f"MCP recipe search: {search_query}")
                search_results = await mcp.search(search_query)
                if search_results:
                    modifiers["search_context"] = search_results[0].get("snippet", "")
                    modifiers["source_url"] = search_results[0].get("url", "")
            except Exception as e:
                logger.warning(f"MCP search failed for meal {meal_id}: {e}")

        enriched_data = await provider.generate_single_meal(
            meal_type=meal_type, modifiers=modifiers, use_leftovers=False
        )

        from dataclasses import asdict

        if hasattr(enriched_data, "__dataclass_fields__"):
            enriched_dict = asdict(enriched_data)
        else:
            enriched_dict = enriched_data if isinstance(enriched_data, dict) else {}

        ingredients_list = enriched_dict.get("ingredients", [])
        instructions = enriched_dict.get("instructions", "")
        prep_time = enriched_dict.get("prep_time_minutes") or 30
        servings = enriched_dict.get("servings") or 4

        ingredients_json = (
            json.dumps(ingredients_list) if isinstance(ingredients_list, list) else None
        )

        meal.title = enriched_dict.get("title") or meal.title
        meal.description = enriched_dict.get("description") or (
            f"A delicious {meal.meal_type} meal"
        )
        meal.cuisine_type = enriched_dict.get("cuisine_type") or meal.cuisine_type
        meal.instructions = instructions
        meal.ingredients_json = ingredients_json
        meal.prep_time_minutes = prep_time
        meal.servings = servings
        meal.source_url = enriched_dict.get("source_url") or None
        meal.status = STATUS_COMPLETED
        meal.approved_at = datetime.now(timezone.utc)

        self.session.add(meal)
        self.session.commit()
        self.session.refresh(meal)

        logger.info(f"Meal {meal_id} approved and completed with recipe details")

        return {
            "success": True,
            "message": "Meal approved and recipe filled",
            "meal": meal.model_dump(),
        }

    def _count_saved_meals_in_plan(self, week_plan_id: int) -> int:
        """Count meals with status in ['approved', 'processing', 'completed'].

        Used to determine if a plan should be considered 'saved' or revert to cache.

        Args:
            week_plan_id: The week plan ID to check.

        Returns:
            Count of saved meals (approved, processing, or completed).
        """
        from sqlalchemy import func

        stmt = (
            select(func.count(Meal.id))
            .where(Meal.week_plan_id == week_plan_id)
            .where(
                Meal.status.in_(
                    [STATUS_APPROVED, STATUS_PROCESSING, STATUS_COMPLETED]  # type: ignore[arg-type]
                )
            )
        )
        return self.session.exec(stmt).one()

    def _get_week_plan_meals_as_dict(self, week_plan_id: int) -> list[dict]:
        """Extract meal data for cache before deleting week plan structure.

        Returns a flat list of all meals in the week plan with essential fields needed to
        reconstruct the week view in frontend cache after DB deletion. Called from
        unapprove_meal() when the current meal being unapproved would be the last
        saved (approved/processing/completed) meal.

        Args:
            week_plan_id: The week plan ID to extract from.

        Returns:
            List of meal dicts with: {title, day_of_week, slot, status,
               cuisine_type, is_leftover, created_at}
        """
        wpm_stmt = select(WeekPlanMeal).where(WeekPlanMeal.week_plan_id == week_plan_id)
        wpm_entries = self.session.exec(wpm_stmt).all()

        cached_meals: list[dict] = []
        for wpm in wpm_entries:
            meal = self.session.get(Meal, wpm.meal_id)
            if not meal:
                continue

            slot_str = wpm.slot.value if hasattr(wpm.slot, "value") else str(wpm.slot)
            day_str = (
                wpm.day_of_week.value
                if hasattr(wpm.day_of_week, "value")
                else str(wpm.day_of_week)
            )

            cached_meals.append(
                {
                    "title": meal.title,
                    "day_of_week": day_str,
                    "slot": slot_str,
                    "status": meal.status,
                    "cuisine_type": meal.cuisine_type,
                    "is_leftover": meal.is_leftover,
                    "created_at": meal.created_at.isoformat()
                    if meal.created_at
                    else None,
                }
            )

        return cached_meals

    def _delete_week_plan_cascade(self, week_plan_id: int, user_id: int) -> dict:
        """Delete week plan and all associated records when last saved meal is removed.

        Called from unapprove_meal() when a meal is reverted to draft and this was the
        LAST saved (approved/processing/completed) meal in the plan. Preserves any
        completed meals as reusable favorites; only deletes draft/rejected meals.

        Args:
            week_plan_id: The week plan to delete.
            user_id: User who triggered the deletion (for ownership verification).

        Returns:
            Dictionary with success status and cleanup summary.
        """
        from sqlalchemy import func

        # 1. Get all WeekPlanMeal entries for this plan
        wp_meals = self.session.exec(
            select(WeekPlanMeal).where(WeekPlanMeal.week_plan_id == week_plan_id)
        ).all()

        meal_ids_to_preserve = set()  # Completed meals we'll keep as favorites

        for wpm in wp_meals:
            # Clear MealReroll references first (FK constraint)
            rerolls = self.session.exec(
                select(MealReroll).where(MealReroll.week_plan_slot_id == wpm.id)
            ).all()
            for reroll in rerolls:
                reroll.week_plan_slot_id = None

            meal = self.session.get(Meal, wpm.meal_id)
            if meal and meal.status == STATUS_COMPLETED:
                meal_ids_to_preserve.add(wpm.meal_id)

            self.session.delete(wpm)

        # 2. Clear AITask.result_week_plan_id references
        tasks = self.session.exec(
            select(AITask).where(AITask.result_week_plan_id == week_plan_id)
        ).all()
        for task in tasks:
            task.result_week_plan_id = None

        # 3. Delete only Draft/Rejected meals (preserve Completed ones)
        draft_meals_stmt = (
            select(Meal)
            .where(Meal.week_plan_id == week_plan_id)
            .where(
                Meal.status.notin_([STATUS_COMPLETED])  # type: ignore[attr-defined]
            )
        )

        for meal in self.session.exec(draft_meals_stmt).all():
            # Verify ownership before deletion
            if meal.user_id != user_id:
                continue

            # Clear AITask.result_meal_id references
            for task in self.session.exec(
                select(AITask).where(AITask.result_meal_id == meal.id)
            ).all():
                task.result_meal_id = None

            # Delete Favorites referencing this meal
            for fav in self.session.exec(
                select(Favorite).where(Favorite.meal_id == meal.id)
            ).all():
                self.session.delete(fav)

            # Delete Shares referencing this meal
            for share in self.session.exec(
                select(Share).where(Share.meal_id == meal.id)
            ).all():
                self.session.delete(share)

            # Null out MealReroll.original_meal_id references
            for reroll_orig in self.session.exec(
                select(MealReroll).where(MealReroll.original_meal_id == meal.id)
            ).all():
                reroll_orig.original_meal_id = None

            # Delete MealReroll records where this meal is the new_meal_id
            for reroll_new in self.session.exec(
                select(MealReroll).where(MealReroll.new_meal_id == meal.id)
            ).all():
                self.session.delete(reroll_new)

            # Null out source_meal_id on leftover meals that copy from this one
            for leftover in self.session.exec(
                select(Meal).where(Meal.source_meal_id == meal.id)
            ).all():
                leftover.source_meal_id = None

            self.session.delete(meal)

        # 4. Delete the WeekPlan itself
        week_plan = self.session.get(WeekPlan, week_plan_id)
        if week_plan and week_plan.user_id == user_id:
            self.session.delete(week_plan)

        self.session.commit()

        preserved_count = len(meal_ids_to_preserve)
        logger.info(
            f"Week plan {week_plan_id} deleted (preserved {preserved_count} completed meals). "
            "Reason: last saved meal was reverted to draft"
        )

        return {
            "success": True,
            "message": "Plan deleted - no meals were approved",
            "preserved_meals": preserved_count,
        }

    def unapprove_meal(self, meal_id: int, user_id: int) -> dict:
        """Reset a completed/approved meal back to draft status for re-generation.

        Clears all recipe fields (instructions, ingredients, etc.) so the meal
        can be rerolled or re-approved from scratch. If this was the last saved
        meal in the week plan, extracts all meal data into cache first, then
        cascade deletes the entire plan structure from DB.

        Args:
            meal_id: The meal ID to unapprove.
            user_id: User performing the action.

        Returns:
            Dictionary with success status, updated meal data, plan_deleted flag,
            and cached_meals array if the week plan was deleted.
        """
        meal = self.session.get(Meal, meal_id)
        if not meal:
            raise ValueError(f"Meal {meal_id} not found")
        if meal.user_id != user_id:
            raise ValueError(f"Access denied to meal {meal_id}")
        if meal.status not in [STATUS_COMPLETED, STATUS_APPROVED, STATUS_PROCESSING]:
            raise ValueError(
                f"Meal {meal_id} has status '{meal.status}' and cannot be unapproved."
            )

        week_plan_id = meal.week_plan_id

        # Count saved meals BEFORE changing status to determine if plan will be empty
        cached_meals: list[dict] = []
        plan_will_be_empty = False
        if week_plan_id:
            current_saved_count = self._count_saved_meals_in_plan(week_plan_id)
            plan_will_be_empty = current_saved_count == 1

            # If this meal is the last saved one, extract ALL meals to cache first
            if plan_will_be_empty:
                cached_meals = self._get_week_plan_meals_as_dict(week_plan_id)

        # Change meal status to approved for re-generation
        meal.status = STATUS_APPROVED
        meal.approved_at = None
        meal.instructions = None
        meal.ingredients_json = None
        meal.prep_time_minutes = None
        meal.servings = None
        meal.source_url = None
        self.session.add(meal)

        # If plan will be empty, cascade delete AFTER saving this meal's draft status
        if week_plan_id and plan_will_be_empty:
            self.session.commit()  # Commit the status change first
            self._delete_week_plan_cascade(week_plan_id, user_id)

            logger.info(
                f"Week plan {week_plan_id} deleted via unapprove (meal {meal_id}). "
                f"Cached {len(cached_meals)} meals for frontend storage."
            )

            return {
                "success": True,
                "plan_deleted": True,
                "cached_meals": cached_meals,
            }

        self.session.commit()
        self.session.refresh(meal)

        logger.info(f"Meal {meal_id} unapproved and reset to draft by user {user_id}")
        return {
            "success": True,
            "meal": meal.model_dump(),
            "plan_deleted": False,
        }

    def _create_draft_meal(
        self, user_id: int, meal_data: dict, week_plan_id: int, status: str
    ) -> Meal:
        """Create a meal in draft status (titles only)."""
        title = str(meal_data.get("title") or "Untitled")
        cuisine_type = meal_data.get("cuisine_type")

        meal_type_str = meal_data.get("meal_type", "lunch")
        if meal_type_str not in ["lunch", "dinner"]:
            meal_type_str = "lunch"

        meal = Meal(
            user_id=user_id,
            title=title,
            description=meal_data.get("description"),
            cuisine_type=cuisine_type,
            meal_type=meal_type_str,
            instructions=None,
            ingredients_json=None,
            prep_time_minutes=None,
            servings=None,
            source_url=None,
            is_ai_generated=True,
            week_plan_id=week_plan_id,
            status=status,
            is_leftover=bool(meal_data.get("is_leftover", False)),
        )
        self.session.add(meal)
        return meal

    def _get_day_of_week(self, day_name: str) -> DayOfWeek:
        """Convert string to DayOfWeek enum."""
        for day in DayOfWeek:
            if day.value.lower() == day_name.lower():
                return day
        return DayOfWeek.MONDAY

    def _create_meal_from_ai(
        self, user_id: int, meal_data: dict, week_plan_id: int
    ) -> Meal:
        """Create Meal from AI response data."""
        title = str(meal_data.get("title") or "Untitled")
        cuisine_type = meal_data.get("cuisine_type")
        instructions = meal_data.get("instructions")
        ingredients = meal_data.get("ingredients")

        meal_type_str = meal_data.get("meal_type", "lunch")
        if meal_type_str not in ["lunch", "dinner"]:
            meal_type_str = "lunch"

        ingredients_json = (
            json.dumps(ingredients)
            if isinstance(ingredients, list)
            else (ingredients if isinstance(ingredients, str) else None)
        )

        meal = Meal(
            user_id=user_id,
            title=title,
            description=meal_data.get("description"),
            cuisine_type=cuisine_type,
            meal_type=meal_type_str,
            instructions=instructions,
            ingredients_json=ingredients_json,
            prep_time_minutes=meal_data.get("prep_time_minutes"),
            servings=meal_data.get("servings"),
            is_ai_generated=True,
            week_plan_id=week_plan_id,
        )
        self.session.add(meal)
        return meal

    # -------------------------------------------------------------------------
    # Single Meal Generation
    # -------------------------------------------------------------------------

    async def generate_single_meal(
        self,
        user_id: int,
        meal_type: str = "lunch",
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preference: Optional[str] = None,
        use_leftovers: bool = False,
    ) -> Meal:
        """Generate a single meal using AI."""
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)

        user_prefs = {
            "dietary_restrictions": dietary_restrictions or [],
            "cuisine_preference": cuisine_preference,
        }

        mt = meal_type if meal_type in ["lunch", "dinner"] else "lunch"
        meal_data_raw = await provider.generate_single_meal(
            meal_type=mt,
            modifiers=user_prefs,
            use_leftovers=use_leftovers if use_leftovers else None,
        )

        from dataclasses import asdict

        if hasattr(meal_data_raw, "__dataclass_fields__"):
            meal_data = asdict(meal_data_raw)
        elif isinstance(meal_data_raw, dict):
            meal_data = meal_data_raw
        else:
            raise TypeError(f"Unexpected meal data type: {type(meal_data_raw)}")

        ingredients = meal_data.get("ingredients", [])
        ingredients_json = (
            json.dumps(ingredients) if isinstance(ingredients, list) else None
        )
        mt_final = mt

        meal = Meal(
            user_id=user_id,
            title=str(meal_data.get("title") or "AI Meal"),
            description=meal_data.get("description"),
            cuisine_type=meal_data.get("cuisine_type"),
            meal_type=mt_final,
            instructions=meal_data.get("instructions"),
            ingredients_json=ingredients_json,
            prep_time_minutes=meal_data.get("prep_time_minutes"),
            servings=meal_data.get("servings"),
            is_ai_generated=True,
            week_plan_id=None,
        )
        self.session.add(meal)
        self.session.commit()
        self.session.refresh(meal)
        return meal

    # -------------------------------------------------------------------------
    # Meal Rerolling
    # -------------------------------------------------------------------------

    async def reroll_meal(
        self,
        user_id: int,
        week_plan_slot_id: int,
        original_meal_id: int,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preference: Optional[str] = None,
        keep_instructions: bool = True,
    ) -> Meal:
        """Generate an alternative meal."""
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        provider_cfg = self._get_provider_config(config)
        provider = get_ai_provider(config.preferred_provider, provider_cfg)

        original_meal = self.session.get(Meal, original_meal_id)
        if not original_meal or original_meal.user_id != user_id:
            raise ValueError(f"Meal {original_meal_id} not found or unauthorized")

        keep_constraints = {
            "cuisine_type": self._parse_cuisines(original_meal.cuisine_type),
            "base_ingredients": self._parse_ingredients(original_meal.ingredients_json),
        }

        user_prefs = {
            "dietary_restrictions": dietary_restrictions or [],
            "preferred_cuisines": cuisine_preference
            or ", ".join(keep_constraints["cuisine_type"]),
        }

        new_data = await provider.reroll_meal(
            original_meal=original_meal,
            modifiers=user_prefs,
            keep_constraints=keep_constraints if keep_instructions else None,
        )

        # Look up the WeekPlanMeal slot by meal_id (frontend only knows meal IDs,
        # not the join-table row IDs). week_plan_slot_id may equal the meal ID
        # when called from the frontend, so we prefer a lookup by meal_id.
        slot_stmt = select(WeekPlanMeal).where(WeekPlanMeal.meal_id == original_meal_id)
        slot = self.session.exec(slot_stmt).first()
        # Fall back to direct ID lookup in case it was passed correctly
        if slot is None and week_plan_slot_id != original_meal_id:
            slot = self.session.get(WeekPlanMeal, week_plan_slot_id)
        wp_id = slot.week_plan_id if slot else None

        # provider.reroll_meal may return a GeneratedMeal dataclass or a dict
        from dataclasses import asdict as _asdict

        if hasattr(new_data, "__dataclass_fields__"):
            new_dict: dict = _asdict(new_data)  # type: ignore[arg-type]
        elif isinstance(new_data, dict):
            new_dict = new_data
        else:
            new_dict = {}

        ingredients = new_dict.get("ingredients", [])
        inj = json.dumps(ingredients) if isinstance(ingredients, list) else None
        mts = slot.slot.value if slot else original_meal.meal_type
        mt_f = mts if mts in ["lunch", "dinner"] else "lunch"

        new_meal = Meal(
            user_id=user_id,
            title=str(new_dict.get("title") or "Rerolled"),
            description=new_dict.get("description"),
            cuisine_type=new_dict.get("cuisine_type"),
            meal_type=mt_f,
            instructions=None,
            ingredients_json=None,
            prep_time_minutes=None,
            servings=None,
            is_ai_generated=True,
            week_plan_id=wp_id,
            status=STATUS_APPROVED,
        )
        self.session.add(new_meal)
        self.session.flush()  # assign new_meal.id before referencing it below

        if slot:
            slot.meal_id = new_meal.id
            self.session.add(slot)

        rr = MealReroll(
            original_meal_id=original_meal_id,
            new_meal_id=new_meal.id,
            week_plan_slot_id=week_plan_slot_id if slot else None,
            trigger_reason="user_reroll",
        )
        self.session.add(rr)

        self.session.commit()
        self.session.refresh(new_meal)
        return new_meal

    def _parse_cuisines(self, cst: Optional[str]) -> List[str]:
        """Parse cuisines."""
        if not cst:
            return []
        return [c.strip() for c in cst.split(",") if c.strip()]

    def _parse_ingredients(self, ij: Optional[str]) -> List[str]:
        """Parse ingredients JSON."""
        if not ij:
            return []
        try:
            p = json.loads(ij)
            return p if isinstance(p, list) else [str(p)]
        except:
            return []

    def get_reroll_history(self, meal_id: int) -> List[MealReroll]:
        """Get reroll history for a meal."""
        statement = select(MealReroll).where(MealReroll.original_meal_id == meal_id)
        return list(self.session.exec(statement).all() or [])

    # -------------------------------------------------------------------------
    # Scheduler Test / Probe
    # -------------------------------------------------------------------------

    async def test_ai_connection(self, user_id: int) -> dict:
        """Send a trivial prompt to the configured AI provider.

        Used by the scheduler test endpoint to verify the full AI call path
        works end-to-end without running a full meal generation.

        Returns a dict with keys:
            success (bool), provider (str), model (str),
            response (str), seed (int)
        """
        import random

        seed = random.randint(1, 9999)

        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        provider_cfg = self._get_provider_config(config)
        provider_name = config.preferred_provider.value

        prompt = (
            f"Reply with exactly one sentence: say hello world and tell me "
            f"that your random seed for this session is {seed}. "
            f"Do not add anything else."
        )

        raw_response: str = ""

        if config.preferred_provider == AIProvider.LLAMACPP:
            import httpx

            base_url = provider_cfg.get("base_url", "http://localhost:8080")
            model = provider_cfg.get("model", "default")
            headers: dict = {}
            if provider_cfg.get("api_key"):
                headers["x-api-key"] = str(provider_cfg["api_key"])
            async with httpx.AsyncClient(
                base_url=base_url,
                timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=5.0),
                headers=headers,
            ) as client:
                resp = await client.post(
                    "/v1/chat/completions",
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": 64,
                        "temperature": 0.5,
                    },
                )
                resp.raise_for_status()
                raw_response = resp.json()["choices"][0]["message"]["content"]

        elif config.preferred_provider in (AIProvider.OPENAI, AIProvider.OPENROUTER):
            from openai import AsyncOpenAI

            client_kwargs: dict = {"api_key": provider_cfg["api_key"]}
            if config.preferred_provider == AIProvider.OPENROUTER:
                client_kwargs["base_url"] = "https://openrouter.ai/api/v1"
            client = AsyncOpenAI(**client_kwargs)
            resp = await client.chat.completions.create(
                model=provider_cfg.get("model", "gpt-4o-mini"),
                messages=[{"role": "user", "content": prompt}],
                max_tokens=64,
                temperature=0.5,
            )
            raw_response = resp.choices[0].message.content or ""

        elif config.preferred_provider == AIProvider.GEMINI:
            import google.generativeai as genai  # type: ignore[import]

            genai.configure(api_key=provider_cfg["api_key"])
            model_obj = genai.GenerativeModel(
                provider_cfg.get("model", "gemini-1.5-flash")
            )
            result = await asyncio.to_thread(model_obj.generate_content, prompt)
            raw_response = result.text or ""

        else:
            raise ValueError(f"Unsupported provider for test: {provider_name}")

        return {
            "success": True,
            "provider": provider_name,
            "model": provider_cfg.get("model", "unknown"),
            "seed": seed,
            "response": raw_response.strip(),
        }

    # -------------------------------------------------------------------------
    # Background Job Queueing Methods
    # -------------------------------------------------------------------------

    def queue_weekly_plan_generation(
        self,
        user_id: int,
        dietary_restrictions: Optional[List[str]] = None,
        cuisine_preferences: Optional[List[str]] = None,
        include_leftovers: bool = False,
        leftovers_frequency: Optional[int] = None,
        leftovers_count: int = 0,
        favorites_count: int = 0,
        modifier_texts: Optional[List[str]] = None,
    ) -> AITask:
        """Queue weekly plan generation as a background job.

        Creates an AITask record and returns immediately without processing.
        The actual job will be processed by the scheduler/background worker.
        Any existing QUEUED or PROCESSING title-generation tasks for this user
        are cancelled before the new one is created, preventing concurrent runs.
        """
        self._ensure_ai_config_exists(user_id)
        config = self.get_user_ai_config(user_id)

        # Cancel any existing in-flight tasks so we never run two generations
        # for the same user simultaneously (which saturates the local LLM server).
        existing = self.session.exec(
            select(AITask).where(
                AITask.user_id == user_id,
                AITask.task_type == "weekly_plan_titles_only",
                AITask.status.in_([AIJobStatus.QUEUED, AIJobStatus.PROCESSING]),  # type: ignore[attr-defined]
            )
        ).all()
        for old_task in existing:
            old_task.status = AIJobStatus.FAILED
            old_task.error_message = "Cancelled: replaced by new generation request"
            old_task.completed_at = datetime.now(timezone.utc)
            self.session.add(old_task)
        if existing:
            self.session.commit()
            logger.info(
                f"Cancelled {len(existing)} in-flight task(s) for user {user_id} "
                "before queuing new generation"
            )

        api_key_field_name = f"{config.preferred_provider.value}_api_key"
        api_key = getattr(config, api_key_field_name, None)
        if not api_key and config.preferred_provider != AIProvider.LLAMACPP:
            raise AIProviderNotConfiguredError(config.preferred_provider)

        parameters = {
            "dietary_restrictions": dietary_restrictions or [],
            "cuisine_preferences": cuisine_preferences or [],
            "include_leftovers": include_leftovers,
            "leftovers_frequency_days": leftovers_frequency,
            "leftovers_count": leftovers_count,
            "favorites_count": favorites_count,
            "modifier_texts": modifier_texts or [],
            "config_snapshot": {
                "preferred_provider": config.preferred_provider.value,
                "model": getattr(
                    config, f"{config.preferred_provider.value}_model", "default"
                ),
                "temperature": config.temperature,
                "max_tokens": config.max_tokens,
            },
        }

        task = AITask(
            user_id=user_id,
            task_type="weekly_plan_titles_only",
            status=AIJobStatus.QUEUED,
            parameters_json=json.dumps(parameters),
        )
        self.session.add(task)
        self.session.commit()
        self.session.refresh(task)

        logger.info(f"Queued weekly plan generation task {task.id} for user {user_id}")
        return task

    def queue_meal_approval(
        self,
        user_id: int,
        meal_id: int,
        use_mcp_search: bool = True,
    ) -> dict[str, Any]:
        """Queue meal approval as a background job.

        Creates an AITask record and returns immediately without processing.
        The actual job will be processed by the scheduler/background worker.

        Returns a dict with keys: task_id, created (bool), existing_task_id (int|None).
        Idempotency: if a parallel approval is already queued/processing for this meal,
        returns the existing task instead of creating a duplicate.
        """
        meal = self.session.get(Meal, meal_id)
        if not meal:
            raise ValueError(f"Meal {meal_id} not found")
        if meal.user_id != user_id:
            raise ValueError(f"Access denied to meal {meal_id}")

        allowed_statuses = [STATUS_DRAFT, STATUS_APPROVED, STATUS_PROCESSING]
        if meal.status not in allowed_statuses:
            raise ValueError(
                f"Cannot queue approval for meal with status '{meal.status}'. "
                f"Only draft or processing meals can be approved."
            )

            # Check for an active existing task for this specific meal.
            existing_tasks = (
                self.session.execute(
                    select(AITask).where(
                        AITask.user_id == user_id,
                        AITask.task_type == "meal_approval",
                        AITask.status.in_(["queued", "processing"]),
                    )
                )
                .scalars()
                .all()
            )
            for t in existing_tasks:
                try:
                    params = json.loads(t.parameters_json)
                    if str(params.get("meal_id")) == str(meal_id):
                        logger.info(
                            f"Idempotent queue request for meal {meal_id} — "
                            f"returning existing task {t.id} (status {t.status})"
                        )
                        return {
                            "task_id": t.id,
                            "created": False,
                            "existing_task_id": t.id,
                        }
                except (json.JSONDecodeError, KeyError):
                    continue

            raise ValueError(
                f"Cannot queue approval for meal with status '{meal.status}'. "
                "Only draft, approved, or processing meals can be queued."
            )

        parameters = {
            "meal_id": meal_id,
            "meal_title": meal.title,
            "meal_type": meal.meal_type,
            "use_mcp_search": use_mcp_search,
            "cuisine_type": meal.cuisine_type,
        }

        task = AITask(
            user_id=user_id,
            task_type="meal_approval",
            status=AIJobStatus.QUEUED,
            parameters_json=json.dumps(parameters),
        )
        self.session.add(task)
        self.session.commit()
        self.session.refresh(task)

        meal.status = "processing"
        self.session.add(meal)
        self.session.commit()

        logger.info(f"Queued meal approval task {task.id} for meal {meal_id}")
        return {"task_id": task.id, "created": True, "existing_task_id": None}

    # -------------------------------------------------------------------------
    # Background Job Worker Methods
    # -------------------------------------------------------------------------

    async def _process_title_generation_job(
        self,
        task_id: int,
        user_id: int,
        parameters: dict,
    ) -> WeeklyPlanGenerationResult:
        """Worker method to process title generation job in background."""
        task = self.session.get(AITask, task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        task.status = AIJobStatus.PROCESSING
        task.started_at = datetime.now(timezone.utc)
        self.session.add(task)
        self.session.commit()

        def _capture_raw() -> None:
            """Write whatever the provider captured to the task record."""
            p = getattr(self, "_last_provider", None)
            raw = getattr(p, "_last_raw_response", None)
            if raw and not task.raw_response:
                # Only overwrite if we haven't already stored structured data
                task.raw_response = raw[:50000]

        auto_approve: bool = bool(parameters.get("auto_approve", False))

        config_snapshot = parameters.get("config_snapshot", {})
        provider_str = (
            config_snapshot.get("preferred_provider", "llamacpp")
            if config_snapshot
            else "llamacpp"
        )

        try:
            if auto_approve:
                # ── Scheduled / auto-approve path ─────────────────────────────
                # Creates DB records immediately and queues recipe approvals.
                result = await self.generate_weekly_plan_titles_only(
                    user_id=user_id,
                    dietary_restrictions=parameters.get("dietary_restrictions", []),
                    cuisine_preferences=parameters.get("cuisine_preferences", []),
                    include_leftovers=parameters.get("include_leftovers", False),
                    leftovers_frequency=parameters.get("leftovers_frequency_days"),
                    leftovers_count=parameters.get("leftovers_count", 0),
                    favorites_count=parameters.get("favorites_count", 0),
                    modifier_texts=parameters.get("modifier_texts", []),
                )

                week_plan_id = result["week_plan"]["id"]

                task.status = AIJobStatus.COMPLETED
                task.result_week_plan_id = week_plan_id
                task.completed_at = datetime.now(timezone.utc)
                try:
                    task.provider_used = AIProvider(provider_str)
                except ValueError:
                    task.provider_used = None

                _capture_raw()
                self.session.add(task)
                self.session.commit()

                draft_meals = result.get("draft_meals", [])
                logger.info(
                    "Auto-approve enabled: queuing %d approval tasks", len(draft_meals)
                )
                for meal_info in draft_meals:
                    meal_id_val = (
                        meal_info.get("id")
                        if isinstance(meal_info, dict)
                        else getattr(meal_info, "id", None)
                    )
                    if meal_id_val is None:
                        continue
                    try:
                        self.queue_meal_approval(
                            user_id=user_id,
                            meal_id=meal_id_val,
                            use_mcp_search=True,
                        )
                    except Exception as approve_err:
                        logger.warning(
                            "Could not queue auto-approval for meal %d: %s",
                            meal_id_val,
                            approve_err,
                        )

                return WeeklyPlanGenerationResult(
                    week_plan=self._get_week_plan_by_id(week_plan_id),
                    meals=[],
                    task=task,
                )

            else:
                # ── Interactive / commit-and-approve path ─────────────────────
                # Calls AI for titles only; stores structured JSON in raw_response.
                # No WeekPlan or Meal records are created here — the user commits
                # the plan on first meal approval via commit_and_approve_meal().
                titles_data = await self.generate_titles_only_no_db(
                    user_id=user_id,
                    dietary_restrictions=parameters.get("dietary_restrictions", []),
                    cuisine_preferences=parameters.get("cuisine_preferences", []),
                    include_leftovers=parameters.get("include_leftovers", False),
                    leftovers_frequency=parameters.get("leftovers_frequency_days"),
                    leftovers_count=parameters.get("leftovers_count", 0),
                    favorites_count=parameters.get("favorites_count", 0),
                    modifier_texts=parameters.get("modifier_texts", []),
                )

                task.raw_response = json.dumps(titles_data)[:50000]
                task.status = AIJobStatus.COMPLETED
                task.result_week_plan_id = None  # plan not committed yet
                task.completed_at = datetime.now(timezone.utc)
                try:
                    task.provider_used = AIProvider(provider_str)
                except ValueError:
                    task.provider_used = None
                self.session.add(task)
                self.session.commit()

                slot_count = len(titles_data.get("slots", []))
                logger.info(
                    "Title generation job %d completed: %d slots cached (no DB plan yet)",
                    task_id,
                    slot_count,
                )
                return WeeklyPlanGenerationResult(
                    week_plan=None,  # type: ignore[arg-type]
                    meals=[],
                    task=task,
                )

        except Exception as e:
            logger.error("Title generation job %d failed: %s", task_id, e)
            task.status = AIJobStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.now(timezone.utc)
            _capture_raw()
            self.session.add(task)
            self.session.commit()
            raise

    async def _process_approval_job(
        self,
        task_id: int,
        user_id: int,
        parameters: dict,
    ) -> dict:
        """Worker method to process meal approval job in background."""
        task = self.session.get(AITask, task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        meal_id = parameters.get("meal_id")
        use_mcp_search = parameters.get("use_mcp_search", True)

        if task.started_at is None:
            task.started_at = datetime.now(timezone.utc)
            self.session.add(task)
            self.session.commit()

        try:
            result = await self.approve_meal_with_details(
                user_id=user_id,
                meal_id=meal_id,
                use_mcp_search=use_mcp_search,
            )

            meal_id_out = result["meal"].get("id") or meal_id

            task.status = AIJobStatus.COMPLETED
            task.result_meal_id = meal_id_out
            task.completed_at = datetime.now(timezone.utc)

            config = self.get_user_ai_config(user_id)
            task.provider_used = config.preferred_provider if config else None

            self.session.add(task)
            self.session.commit()

            updated_meal = self.session.get(Meal, meal_id_out)
            task.result_week_plan_id = (
                updated_meal.week_plan_id if updated_meal else None
            )
            self.session.add(task)
            self.session.commit()

            logger.info(f"Job {task_id} completed successfully for meal {meal_id}")
            return result

        except Exception as e:
            logger.error(f"Approval job {task_id} failed: {e}")
            task.status = AIJobStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.now(timezone.utc)
            self.session.add(task)
            self.session.commit()

            meal = self.session.get(Meal, meal_id)
            if meal and meal.status == "processing":
                meal.status = STATUS_APPROVED
                self.session.add(meal)
                self.session.commit()

            raise

    def _get_week_plan_by_id(self, week_plan_id: int) -> WeekPlan:
        """Get a week plan by ID."""
        return self.session.get(WeekPlan, week_plan_id)

    def _delete_week_plan_and_meals(self, week_plan_id: int) -> None:
        """Delete a week plan and its AI-generated meals.

        Favourite meals (is_ai_generated=False) placed inside the plan are
        left untouched — only their WeekPlanMeal slot entry is removed.
        """
        wpm_list = list(
            self.session.exec(
                select(WeekPlanMeal).where(WeekPlanMeal.week_plan_id == week_plan_id)
            ).all()
        )
        meal_ids = [wpm.meal_id for wpm in wpm_list]

        # Remove slot assignments first (FK child)
        for wpm in wpm_list:
            self.session.delete(wpm)
        self.session.flush()

        # Delete only AI-generated meals; null out week_plan_id on non-AI meals
        # (favourites) so the week_plan delete below doesn't trip the FK constraint.
        for meal_id in meal_ids:
            meal = self.session.get(Meal, meal_id)
            if not meal:
                continue
            if not meal.is_ai_generated:
                meal.week_plan_id = None
                self.session.add(meal)
                continue

            # Null out AITask references
            for task in self.session.exec(
                select(AITask).where(AITask.result_meal_id == meal_id)
            ).all():
                task.result_meal_id = None
                self.session.add(task)

            # Null or delete MealReroll references
            for reroll in self.session.exec(
                select(MealReroll).where(MealReroll.original_meal_id == meal_id)
            ).all():
                reroll.original_meal_id = None
                self.session.add(reroll)
            for reroll in self.session.exec(
                select(MealReroll).where(MealReroll.new_meal_id == meal_id)
            ).all():
                self.session.delete(reroll)

            # Null source_meal_id on leftover copies
            for leftover in self.session.exec(
                select(Meal).where(Meal.source_meal_id == meal_id)
            ).all():
                leftover.source_meal_id = None
                self.session.add(leftover)

            self.session.flush()
            self.session.delete(meal)

        # Finally delete the week plan record itself
        week_plan = self.session.get(WeekPlan, week_plan_id)
        if week_plan:
            self.session.delete(week_plan)
        self.session.flush()


def get_ai_meal_planner_service(session: Session) -> AIMealPlannerService:
    """Factory function for creating service instance."""
    return AIMealPlannerService(session)


async def process_queued_task(
    task_id: int,
    user_id: int,
    session: Session,
) -> AITask:
    """Process a queued AI task (called by scheduler).

    This is the entry point for background job processing.
    It fetches the task and routes to appropriate worker method.
    """
    planner = AIMealPlannerService(session)

    task = planner.session.get(AITask, task_id)
    if not task:
        raise ValueError(f"Task {task_id} not found")

    if task.user_id != user_id:
        raise ValueError(f"Access denied to task {task_id}")

    parameters_json = task.parameters_json or "{}"
    params = json.loads(parameters_json)

    job_timeout_seconds = 600

    if task.status == AIJobStatus.PROCESSING and task.started_at:
        elapsed = (datetime.now(timezone.utc) - task.started_at).total_seconds()
        if elapsed > job_timeout_seconds:
            task.status = AIJobStatus.FAILED
            task.error_message = (
                f"Job exceeded timeout of {job_timeout_seconds} seconds"
            )
            task.completed_at = datetime.now(timezone.utc)
            planner.session.add(task)
            planner.session.commit()
            raise AITaskTimeoutError(task_id, job_timeout_seconds)

    try:
        if task.task_type == "weekly_plan_titles_only":
            await planner._process_title_generation_job(task_id, user_id, params)
        elif task.task_type == "meal_approval":
            await planner._process_approval_job(task_id, user_id, params)
        else:
            raise ValueError(f"Unknown task type: {task.task_type}")
    except AITaskTimeoutError:
        raise
    except Exception as e:
        logger.error(f"Failed to process task {task_id}: {e}")
        if task.status not in [AIJobStatus.FAILED, AIJobStatus.COMPLETED]:
            task.status = AIJobStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.now(timezone.utc)
            planner.session.add(task)
            planner.session.commit()
        raise

    return planner.session.get(AITask, task_id)


__all__ = [
    "AIMealPlannerService",
    "get_ai_meal_planner_service",
    "process_queued_task",
    "AIMealPlannerError",
    "AIProviderNotConfiguredError",
    "UserAIConfigNotFoundError",
    "AITaskTimeoutError",
    "WeeklyPlanGenerationResult",
]
