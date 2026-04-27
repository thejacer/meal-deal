"""Meal management API endpoints."""

import logging
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlmodel import Session

from app.api.deps import get_current_user, get_optional_current_user
from app.api.schemas.meals import MealCreate, MealUpdate
from app.core.db import get_session
from app.services.meals_service import MealNotFoundError, MealsService


class MoveMealRequest(BaseModel):
    """Request to move a meal to a different day/slot."""

    meal_id: int
    target_day: str  # e.g. "Monday"
    target_slot: str  # "lunch" or "dinner"


logger = logging.getLogger(__name__)

router = APIRouter()


def get_meals_service(session: Session = Depends(get_session)) -> MealsService:
    """Dependency to create MealsService with database session."""
    return MealsService(session)


@router.get("")
async def list_meals_paginated(
    current_user_id: Optional[int] = Depends(get_optional_current_user),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    meal_type: Optional[str] = Query(default=None, description="Filter by meal type"),
    cuisine_type: Optional[str] = Query(
        default=None, description="Filter by cuisine type"
    ),
    search: Optional[str] = Query(default=None, description="Search query"),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get paginated meals with optional filtering and search.

    Returns paginated list of meals. If authenticated, can filter by user or
    apply additional filters for meal type, cuisine type, or search terms.

    Args:
        current_user_id: Optional authenticated user ID.
        page: Page number (1-indexed).
        page_size: Number of items per page.
        meal_type: Filter by meal type (lunch/dinner).
        cuisine_type: Filter by cuisine type.
        search: Search query for title/description.
        service: MealsService instance.

    Returns:
        Paginated meals response with data and metadata.
    """
    result = service.get_meals_paginated(
        user_id=current_user_id,
        page=page,
        page_size=page_size,
        meal_type=meal_type,
        cuisine_type=cuisine_type,
        search_query=search,
    )
    return result.to_dict()


@router.get("/my")
async def get_current_user_meals(
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> List[dict]:
    """Get all meals for the currently authenticated user.

    Requires authentication. Returns a list of all meals created by the
    current user.

    Args:
        current_user_id: ID of the authenticated user.
        service: MealsService instance.

    Returns:
        List of meal dictionaries belonging to the user.

    Raises:
        HTTPException: 401 if not authenticated.
    """
    meals = service.get_meals_by_user(current_user_id)
    return [meal.model_dump() for meal in meals]


@router.get("/by-user/{user_id}")
async def get_user_meals(
    user_id: int,
    current_user_id: Optional[int] = Depends(get_optional_current_user),
    service: MealsService = Depends(get_meals_service),
) -> List[dict]:
    """Get meals for a specific user.

    Verifies ownership - authenticated users can only view their own meals
    or the specified user's meals if they are that user.

    Args:
        user_id: ID of the user to get meals for.
        current_user_id: Optional authenticated user ID.
        service: MealsService instance.

    Returns:
        List of meal dictionaries for the requested user.

    Raises:
        HTTPException: 403 if attempting to view another user's meals.
    """
    if current_user_id is not None and current_user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view this user's meals",
        )
    meals = service.get_meals_by_user(user_id)
    return [meal.model_dump() for meal in meals]


@router.get("/week-plans")
async def list_week_plans_for_month(
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """List all week plans whose ISO week overlaps with the given month.

    Returns a lightweight summary (no recipe blobs) suitable for rendering
    a monthly calendar view.
    """
    plans = service.list_week_plans_for_month(current_user_id, year, month)
    return {"week_plans": plans}


@router.get("/search")
async def search_meals(
    query: Optional[str] = Query(default=None, description="Search query"),
    q: Optional[str] = Query(
        default=None, description="Search query (alias for query)"
    ),
    current_user_id: Optional[int] = Depends(get_optional_current_user),
    limit: int = Query(default=20, ge=1, le=100, description="Max results"),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Search meals by title or description.

    Args:
        query: Search query string (required).
        current_user_id: Optional authenticated user ID to filter by user.
        limit: Maximum number of results to return.
        service: MealsService instance.

    Returns:
        Search results with matching meals and count.
    """
    search_term: str = query or q or ""
    if not search_term:
        return {"data": [], "query": "", "count": 0}
    results = service.search_meals(
        query=search_term,
        user_id=current_user_id,
        limit=limit,
    )
    return {
        "data": [meal.model_dump() for meal in results],
        "query": search_term,
        "count": len(results),
    }


@router.get("/{meal_id}")
async def get_meal(
    meal_id: int,
    current_user_id: Optional[int] = Depends(get_optional_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get a single meal by ID.

    Args:
        meal_id: ID of the meal to retrieve.
        current_user_id: Optional authenticated user ID.
        service: MealsService instance.

    Returns:
        Meal dictionary if found.

    Raises:
        HTTPException: 404 if meal not found.
    """
    try:
        meal = service.get_meal_by_id(meal_id)
        return meal.model_dump()
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.put("/{meal_id}")
async def update_meal(
    meal_id: int,
    request: MealUpdate,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Update an existing meal.

    Requires authentication and ownership of the meal. Only non-null fields
    from the request will be updated.

    Args:
        meal_id: ID of the meal to update.
        request: UpdateMealRequest with fields to update.
        current_user_id: ID of the authenticated user.
        service: MealsService instance.

    Returns:
        Updated meal dictionary.

    Raises:
        HTTPException: 400 if no data provided, 403 if not owner, 404 if not found.
    """
    # Check if any fields are being updated (must have at least one non-None value)
    updates = {k: v for k, v in request.model_dump().items() if v is not None}

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update data provided. At least one field must be specified.",
        )

    # Verify meal exists before checking ownership
    try:
        meal = service.get_meal_by_id(meal_id)

        # Verify ownership - only the owner can update their meal
        if meal.user_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to update this meal",
            )
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    try:
        updated_meal = service.update_meal(meal_id=meal_id, **updates)
        return updated_meal.model_dump()
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("")
async def create_meal(
    request: MealCreate,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Create a new meal for the authenticated user.

    Requires authentication. Creates a new meal with the provided data and
    associates it with the authenticated user's ID.

    Args:
        request: MealCreate request with meal details.
        current_user_id: ID of the authenticated user.
        service: MealsService instance.

    Returns:
        Created meal dictionary.

    Raises:
        HTTPException: 400 if creation fails, 500 for server errors.
    """
    try:
        data = request.model_dump()
        data["user_id"] = current_user_id
        meal = service.create_meal(**data)
        return meal.model_dump()
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except IntegrityError as e:
        logger.error(f"Database integrity error creating meal: {e}", exc_info=True)
        raise HTTPException(
            status_code=400,
            detail=f"Failed to create meal due to invalid data: {str(e)}",
        ) from e
    except OperationalError as e:
        logger.error(f"Database operational error creating meal: {e}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database service temporarily unavailable"
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error creating meal: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to create meal: {str(e)}"
        ) from e


@router.get("/week-plan/list")
async def list_all_week_plans(
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """List all week plans for the current user (newest first).

    Lightweight response (id, name, created_at, week_start) for use in
    the AI Planner week-picker dropdown.
    """
    plans = service.list_all_week_plans(current_user_id)
    return {"week_plans": plans}


@router.get("/week-plan/current")
async def get_current_week_plan(
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get the most recent week plan for the current user.

    Returns the latest week plan with all meals. Returns null if none exists.
    Used on app load to display the current week's menu automatically.
    """
    result = service.get_current_week_plan(current_user_id)
    if result is None:
        return {"week_plan": None, "meals": []}
    return {
        "week_plan": {k: v for k, v in result.items() if k != "meals"},
        "meals": result.get("meals", []),
    }


@router.post("/week-plan/{week_plan_id}/move-meal")
async def move_meal_in_plan(
    week_plan_id: int,
    request: MoveMealRequest,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Move a meal to a different day/slot within the same week plan.

    Swaps the target slot if it already has a meal (the displaced meal moves
    to the source slot). Validates ownership of both the plan and the meal.
    """
    try:
        result = service.move_meal_in_plan(
            week_plan_id=week_plan_id,
            meal_id=request.meal_id,
            target_day=request.target_day,
            target_slot=request.target_slot,
            user_id=current_user_id,
        )
        return result
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/week-plan/{week_plan_id}/share")
async def share_week_plan(
    week_plan_id: int,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Generate a public share token for a week plan.

    If the plan already has a token, returns the existing one.
    The token can be used in GET /meals/shared/{token} (no auth required).
    """
    try:
        token = service.share_week_plan(week_plan_id, current_user_id)
        return {"share_token": token}
    except MealNotFoundError:
        raise HTTPException(status_code=404, detail="Week plan not found")
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.get("/shared/{token}")
async def get_shared_week_plan(
    token: str,
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get a publicly shared week plan by share token (no authentication required)."""
    result = service.get_week_plan_by_share_token(token)
    if result is None:
        raise HTTPException(
            status_code=404, detail="Shared plan not found or link has expired"
        )
    return {"week_plan": result, "meals": result.get("meals", [])}


@router.get("/week-plan/{week_plan_id}")
async def get_week_plan_with_meals(
    week_plan_id: int,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get a week plan by ID with all assigned meals.

    Requires authentication. Returns the week plan details including all
    meal assignments with their day_of_week and slot information.

    Args:
        week_plan_id: ID of the week plan to retrieve.
        current_user_id: Current authenticated user for ownership verification.
        service: MealsService instance.

    Returns:
        Week plan data with meals array.

    Raises:
        HTTPException: 404 if not found, 403 if access denied.
    """
    try:
        result = service.get_week_plan_with_meals(week_plan_id)

        # Verify ownership for authenticated requests
        if result["user_id"] != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this week plan",
            )

        return {"week_plan": result, "meals": result.get("meals", [])}
    except MealNotFoundError:
        raise HTTPException(status_code=404, detail="Week plan not found")


@router.get("/ingredients/master-list")
async def get_master_ingredients_list(
    current_user_id: int = Depends(get_current_user),
    week_plan_ids: Optional[str] = Query(
        default=None, description="Comma-separated list of week plan IDs to filter by"
    ),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Get aggregated master list of all ingredients from approved/completed meals.

    Returns a deduplicated, sorted list of all ingredients across all meals
    that have been approved (status=completed) for the current user.
    Also returns a breakdown by meal and an optional grouping by week.

    Args:
        current_user_id: ID of the authenticated user.
        week_plan_ids: Optional comma-separated string of week plan IDs to filter by.
        service: MealsService instance.

    Returns:
        Master ingredients list with counts, meal references, and
        optional week groupings.
    """
    ids = None
    if week_plan_ids:
        ids = [int(x) for x in week_plan_ids.split(",") if x.strip()]
    result = service.get_master_ingredients_list(current_user_id, ids)
    return result


@router.delete("/{meal_id}")
async def delete_meal(
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
    service: MealsService = Depends(get_meals_service),
) -> dict:
    """Delete a meal by ID.

    Requires authentication and ownership of the meal. Only the meal owner
    can delete their meals.

    Args:
        meal_id: ID of the meal to delete.
        current_user_id: ID of the authenticated user.
        service: MealsService instance.

    Returns:
        Success message if deleted successfully.

    Raises:
        HTTPException: 403 if not owner, 404 if not found.
    """
    # Verify meal exists and check ownership before deletion
    try:
        meal = service.get_meal_by_id(meal_id)

        if meal.user_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to delete this meal",
            )
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    try:
        service.delete_meal(meal_id=meal_id)
        return {"message": "Meal deleted successfully"}
    except MealNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except SQLAlchemyError as e:
        logger.error(f"Database error deleting meal {meal_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete meal due to a database error: {str(e)}",
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error deleting meal {meal_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to delete meal: {str(e)}"
        ) from e
