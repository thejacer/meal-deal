"""
Models package for meal deal application.
"""

# AI Provider models
from app.models.ai_provider import (
    AIJobStatus,
    AIProvider,
    AITask,
    AITaskCreate,
    AITaskResponse,
    MealReroll,
    MealRerollCreate,
    UserAIConfig,
    UserAIConfigBase,
    UserAIConfigCreate,
)
from app.models.favorite import Favorite
from app.models.meal import (
    Meal,
    MealCreate,
    MealUpdate,
)
from app.models.plan_modifier import (
    PlanModifier,
    PlanModifierBase,
    PlanModifierCreate,
    PlanModifierUpdate,
)
from app.models.share import Share, ShareCreate, ShareResponse, ShareUpdate
from app.models.token import RefreshToken
from app.models.user import User, UserCreate
from app.models.week_plan import (
    DayOfWeek,
    MealSlot,
    WeekPlan,
    WeekPlanBase,
    WeekPlanCreate,
    WeekPlanMeal,
    WeekPlanMealBase,
    WeekPlanMealCreate,
    WeekPlanMealUpdate,
    WeekPlanUpdate,
    WeekPlanUpdate as WeekPlanUpdateBase,
)

__all__ = [
    # User
    "User",
    "UserCreate",
    # Meal
    "Meal",
    "MealCreate",
    "MealUpdate",
    # Favorite
    "Favorite",
    # Share
    "Share",
    "ShareCreate",
    "ShareUpdate",
    "ShareResponse",
    # Token
    "RefreshToken",
    # Plan Modifiers
    "PlanModifier",
    "PlanModifierBase",
    "PlanModifierCreate",
    "PlanModifierUpdate",
    # Week Plans
    "WeekPlan",
    "WeekPlanBase",
    "WeekPlanCreate",
    "WeekPlanUpdate",
    "WeekPlanMeal",
    "WeekPlanMealBase",
    "WeekPlanMealCreate",
    "WeekPlanMealUpdate",
    "DayOfWeek",
    "MealSlot",
    # AI Provider Models
    "AIProvider",
    "AIJobStatus",
    "UserAIConfig",
    "UserAIConfigBase",
    "UserAIConfigCreate",
    "AITask",
    "AITaskCreate",
    "AITaskResponse",
    "MealReroll",
    "MealRerollCreate",
]
