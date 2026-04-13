"""Plan modifier management API endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.api.deps import get_current_user, get_optional_current_user
from app.core.db import get_session
from app.models.plan_modifier import (
    PlanModifierCreate,
    PlanModifierUpdate,
)
from app.services.plan_modifier_service import (
    PlanModifierNotFoundError,
    PlanModifierService,
)

router = APIRouter()


def get_plan_modifier_service(
    session: Session = Depends(get_session),
) -> PlanModifierService:
    """Dependency to create PlanModifierService with database session."""
    return PlanModifierService(session)


@router.get("", response_model=List[dict])
async def list_modifiers(
    current_user_id: Optional[int] = Depends(get_optional_current_user),
    service: PlanModifierService = Depends(get_plan_modifier_service),
) -> List[dict]:
    """Get modifiers with optional user filtering.

    Returns a list of all system modifiers or user-specific modifiers if authenticated.

    Args:
        current_user_id: Optional authenticated user ID.
        service: PlanModifierService instance.

    Returns:
        List of modifier dictionaries.

    Raises:
        HTTPException: 401 if user_id is missing for unauthenticated requests.
    """
    if current_user_id is None:
        raise HTTPException(status_code=401, detail="Authentication required")

    modifiers = service.get_user_modifiers(current_user_id)
    return [m.model_dump() for m in modifiers]


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED)
async def create_modifier(
    request: PlanModifierCreate,
    current_user_id: int = Depends(get_current_user),
    service: PlanModifierService = Depends(get_plan_modifier_service),
) -> dict:
    """Create a new plan modifier.

    Creates a new modifier badge for the authenticated user. Modifiers are
    free-text natural language instructions that can be applied to meal plans.

    Args:
        request: Modifier create schema with text and optional color.
        current_user_id: ID of the authenticated user.
        service: PlanModifierService instance.

    Returns:
        The created modifier dictionary.

    Raises:
        HTTPException: 401 if not authenticated, 422 for validation errors.
    """
    try:
        modifier = service.create_modifier(
            user_id=current_user_id,
            text=request.text,
            color=request.color or "#ec4899",
        )
        return modifier.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{modifier_id}", response_model=dict)
async def update_modifier(
    modifier_id: int,
    request: PlanModifierUpdate,
    current_user_id: int = Depends(get_current_user),
    service: PlanModifierService = Depends(get_plan_modifier_service),
) -> dict:
    """Update an existing plan modifier.

    Updates the text and/or color of a modifier owned by the authenticated user.
    Partial updates are supported - only provide fields to change.

    Args:
        modifier_id: ID of the modifier to update.
        request: Modifier update schema with optional text and color.
        current_user_id: ID of the authenticated user.
        service: PlanModifierService instance.

    Returns:
        The updated modifier dictionary.

    Raises:
        HTTPException: 401 if not authenticated, 404 if modifier not found,
                       422 for validation errors.
    """
    try:
        modifier = service.update_modifier(
            modifier_id=modifier_id,
            user_id=current_user_id,
            text=request.text,
            color=request.color,
        )
        return modifier.model_dump()
    except PlanModifierNotFoundError:
        raise HTTPException(status_code=404, detail="Modifier not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{modifier_id}", response_model=dict)
async def delete_modifier(
    modifier_id: int,
    current_user_id: int = Depends(get_current_user),
    service: PlanModifierService = Depends(get_plan_modifier_service),
) -> dict:
    """Delete a plan modifier.

    Permanently removes a modifier owned by the authenticated user.

    Args:
        modifier_id: ID of the modifier to delete.
        current_user_id: ID of the authenticated user.
        service: PlanModifierService instance.

    Returns:
        The deleted modifier dictionary.

    Raises:
        HTTPException: 401 if not authenticated, 404 if modifier not found.
    """
    try:
        modifier = service.delete_modifier(
            modifier_id=modifier_id,
            user_id=current_user_id,
        )
        return modifier.model_dump()
    except PlanModifierNotFoundError:
        raise HTTPException(status_code=404, detail="Modifier not found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{modifier_id}", response_model=dict)
async def get_modifier(
    modifier_id: int,
    current_user_id: int = Depends(get_current_user),
    service: PlanModifierService = Depends(get_plan_modifier_service),
) -> dict:
    """Get a single modifier by ID.

    Returns details of a specific modifier owned by the authenticated user.

    Args:
        modifier_id: ID of the modifier to retrieve.
        current_user_id: ID of the authenticated user.
        service: PlanModifierService instance.

    Returns:
        The modifier dictionary.

    Raises:
        HTTPException: 401 if not authenticated, 404 if modifier not found.
    """
    try:
        modifier = service.get_modifier_by_id(modifier_id, current_user_id)
        return modifier.model_dump()
    except PlanModifierNotFoundError:
        raise HTTPException(status_code=404, detail="Modifier not found")
