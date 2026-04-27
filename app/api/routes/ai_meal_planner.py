"""AI Meal Planner API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.api.deps import get_current_user
from app.core.db import get_session
from app.api.schemas.ai_meal_planner import (
    AITaskResponse,
    ApproveMealRequest,
    CommitAndApproveRequest,
    MealRerollRequest,
    ProviderHealthResponse,
    SchedulerTestResponse,
    SchedulerTriggerResponse,
    SingleMealGenerateRequest,
    UserAIConfigCreate,
    UserAIConfigResponse,
    WeeklyPlanGenerateRequest,
    WeeklyPlanGenerateTitlesOnlyRequest,
    TaskQueueHealthResponse,
)
from app.services.ai_meal_planner import (
    AIMealPlannerService,
    AIProviderNotConfiguredError,
    UserAIConfigNotFoundError,
    WeekPlanAlreadyExistsError,
)

router = APIRouter(prefix="/ai-meal-planner", tags=["AI Meal Planner"])


def get_ai_service(session: Session = Depends(get_session)) -> AIMealPlannerService:
    """Get AI meal planner service instance."""
    return AIMealPlannerService(session)


# -----------------------------------------------------------------------------
# User Configuration Endpoints
# -----------------------------------------------------------------------------


@router.get("/config", response_model=UserAIConfigResponse)
async def get_ai_config(
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Get user's AI configuration.

    Returns the user's current AI provider settings including model preferences,
    generation parameters, and whether API keys are set (masked values returned).
    """
    config = service.get_user_ai_config(current_user_id)
    if not config:
        return {
            "id": 0,
            "user_id": current_user_id,
            "preferred_provider": "llamacpp",
            "temperature": 0.7,
            "max_tokens": -1,
            "openai_api_key": "********",
            "gemini_api_key": "********",
            "openrouter_api_key": "********",
            "llama_cpp_url": "http://192.168.1.198:8085",
            "llama_cpp_use_mcp_search": True,
            "openai_model": "gpt-4o-mini",
            "gemini_model": "gemini-1.5-flash",
            "openrouter_model": "google/gemini-2.0-flash-exp:free",
            "llama_cpp_model": "Qwen3.5-122B-A10B-UD-Q3_K_XL-00001-of-00003.gguf",
            "auto_generation_enabled": False,
            "auto_gen_leftovers_count": 2,
            "auto_gen_favorites_count": 1,
            "auto_gen_auto_approve": True,
        }

    return UserAIConfigResponse(
        id=config.id,
        user_id=config.user_id,
        preferred_provider=config.preferred_provider.value,
        openai_api_key="********",
        gemini_api_key="********",
        openrouter_api_key="********",
        llama_cpp_url=config.llama_cpp_url,
        llama_cpp_use_mcp_search=config.llama_cpp_use_mcp_search,
        openai_model=config.openai_model,
        gemini_model=config.gemini_model,
        openrouter_model=config.openrouter_model,
        llama_cpp_model=config.llama_cpp_model,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        auto_generation_enabled=config.auto_generation_enabled,
        auto_gen_leftovers_count=config.auto_gen_leftovers_count,
        auto_gen_favorites_count=config.auto_gen_favorites_count,
        auto_gen_auto_approve=config.auto_gen_auto_approve,
    ).model_dump()


@router.post("/config", response_model=UserAIConfigResponse)
async def update_ai_config(
    config_data: UserAIConfigCreate,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Update user's AI configuration.

    Updates API keys, model preferences, and generation parameters for the
    specified AI provider. At least one API key should be set based on
    preferred_provider.
    """
    service.update_user_ai_config(current_user_id, config_data.model_dump())

    updated = service.get_user_ai_config(current_user_id)
    return UserAIConfigResponse(
        id=updated.id,
        user_id=updated.user_id,
        preferred_provider=updated.preferred_provider.value,
        openai_api_key="********",
        gemini_api_key="********",
        openrouter_api_key="********",
        llama_cpp_url=updated.llama_cpp_url,
        llama_cpp_use_mcp_search=updated.llama_cpp_use_mcp_search,
        openai_model=updated.openai_model,
        gemini_model=updated.gemini_model,
        openrouter_model=updated.openrouter_model,
        llama_cpp_model=updated.llama_cpp_model,
        temperature=updated.temperature,
        max_tokens=updated.max_tokens,
        auto_generation_enabled=updated.auto_generation_enabled,
        auto_gen_leftovers_count=updated.auto_gen_leftovers_count,
        auto_gen_favorites_count=updated.auto_gen_favorites_count,
        auto_gen_auto_approve=updated.auto_gen_auto_approve,
    ).model_dump()


@router.get("/config/health", response_model=ProviderHealthResponse)
async def check_provider_health(
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> ProviderHealthResponse:
    """Check health status of configured AI provider.

    Tests connectivity to the selected AI provider and returns whether
    it's operational along with available model information.
    """
    try:
        health = service.check_provider_health(current_user_id)
        return ProviderHealthResponse(**health)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Provider health check failed: {str(e)}",
        )


# -----------------------------------------------------------------------------
# Scheduler Control Endpoints
# -----------------------------------------------------------------------------


@router.get("/scheduler/status")
async def get_scheduler_status(
    current_user_id: int = Depends(get_current_user),
) -> dict:
    """Get the current scheduler status and last check results.

    Returns whether the scheduler is running, when it last checked,
    how many users were evaluated, and how many tasks were queued.
    """
    from app.core.scheduler import get_scheduler

    scheduler = get_scheduler()
    return {
        "running": scheduler.scheduler.running,
        "jobs_count": len(scheduler.scheduler.get_jobs()),
        "last_check_at": scheduler.last_check_at.isoformat()
        if scheduler.last_check_at
        else None,
        "last_check_users": scheduler.last_check_users,
        "last_check_tasks_queued": scheduler.last_check_tasks_queued,
        "last_check_error": scheduler.last_check_error,
    }


@router.post("/scheduler/trigger", response_model=SchedulerTriggerResponse)
async def trigger_scheduler_now(
    current_user_id: int = Depends(get_current_user),
) -> SchedulerTriggerResponse:
    """Force the scheduler to run immediately for all users with scheduling enabled.

    Bypasses the hourly cron window and queues a generation task for every user
    whose schedule has ``is_scheduled=True``, regardless of their configured
    time or day. Useful for testing and manual overrides.

    Returns a summary of how many users were checked and which task IDs were queued.
    """
    from app.core.scheduler import get_scheduler

    scheduler = get_scheduler()
    try:
        result = await scheduler.trigger_now()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scheduler trigger failed: {str(e)}",
        )

    users_checked: int = result["users_checked"]
    task_ids: list[int] = result["task_ids"]
    tasks_queued = len(task_ids)

    if users_checked == 0:
        message = "No users have scheduling enabled. Enable the schedule toggle first."
    elif tasks_queued == 0:
        message = (
            f"Checked {users_checked} scheduled user(s) but no tasks were queued "
            "(check logs for per-user errors, e.g. missing AI config)."
        )
    else:
        message = (
            f"Queued {tasks_queued} generation task(s) for {users_checked} "
            f"scheduled user(s). Task IDs: {task_ids}"
        )

    return SchedulerTriggerResponse(
        triggered=True,
        users_checked=users_checked,
        tasks_queued=tasks_queued,
        task_ids=task_ids,
        message=message,
    )


@router.post("/scheduler/test-ai", response_model=SchedulerTestResponse)
async def test_scheduler_ai(
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> SchedulerTestResponse:
    """Send a trivial hello-world prompt to the configured AI provider.

    Proves the full scheduler → AI call path works without running a full
    meal generation. Returns the raw AI response and the random seed used.
    """
    try:
        result = await service.test_ai_connection(current_user_id)
        return SchedulerTestResponse(**result)
    except Exception as e:
        return SchedulerTestResponse(
            success=False,
            provider="unknown",
            model="unknown",
            seed=0,
            response="",
            error=str(e),
        )


# -----------------------------------------------------------------------------
# Generation Endpoints
# -----------------------------------------------------------------------------


@router.post("/plans/generate", response_model=dict)
async def generate_weekly_plan(
    request: WeeklyPlanGenerateRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Generate a new weekly meal plan.

    Uses the user's configured AI provider to generate 7 days of lunch and
    dinner meals based on dietary restrictions and cuisine preferences.
    Returns the newly created week plan with all generated meals.

    Note: This is an async operation - check task status if processing time may be long.
    """
    try:
        result = await service.generate_weekly_plan(
            user_id=current_user_id,
            dietary_restrictions=request.dietary_restrictions,
            cuisine_preferences=request.cuisine_preferences,
            include_leftovers=request.include_leftovers,
            leftovers_frequency=request.leftovers_frequency_days,
            is_scheduled=False,
        )

        return {
            "success": True,
            "week_plan": result.week_plan.model_dump(),
            "meals": [meal.model_dump() for meal in result.meals],
            "task_id": result.task.id if result.task else None,
        }
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except AIProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"API key required for {e.provider.value}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate weekly plan: {str(e)}",
        )


@router.post("/meals/generate", response_model=dict)
async def generate_single_meal(
    request: SingleMealGenerateRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Generate a single meal.

    Useful for adding individual meals or creating meals with specific
    constraints. Returns the generated meal with full recipe details.
    """
    try:
        meal = await service.generate_single_meal(
            user_id=current_user_id,
            meal_type=request.meal_type,
            dietary_restrictions=request.dietary_restrictions,
            cuisine_preference=request.cuisine_preference,
            use_leftovers=request.use_leftovers,
        )

        return {
            "success": True,
            "meal": meal.model_dump(),
        }
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except AIProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"API key required for {e.provider.value}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate meal: {str(e)}",
        )


@router.post("/plans/slots/{slot_id}/reroll", response_model=dict)
async def reroll_meal_slot(
    slot_id: int,
    request: MealRerollRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Reroll a meal in a week plan.

    Generates a new alternative meal to replace an existing one while
    optionally preserving recipe instructions from the original.
    Returns both the new meal and reroll history record.
    """
    # Validate slot_id matches request
    if slot_id != request.week_plan_slot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="URL slot ID must match request body",
        )

    try:
        new_meal = await service.reroll_meal(
            user_id=current_user_id,
            week_plan_slot_id=request.week_plan_slot_id,
            original_meal_id=request.original_meal_id,
            dietary_restrictions=request.dietary_restrictions,
            cuisine_preference=request.cuisine_preference,
            keep_instructions=request.keep_instructions,
        )

        return {
            "success": True,
            "new_meal": new_meal.model_dump(),
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        )
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except AIProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"API key required for {e.provider.value}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reroll meal: {str(e)}",
        )


@router.get("/tasks/queue-health", response_model=TaskQueueHealthResponse)
async def get_task_queue_health(
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> TaskQueueHealthResponse:
    """Get task queue health and statistics.

    Returns counts of queued, processing, and recently completed tasks.
    Useful for monitoring system load and background job processing status.
    """
    from datetime import datetime, timedelta
    from sqlmodel import func, select

    from app.models.ai_provider import AIJobStatus, AITask

    # Count queued tasks
    stmt_queued = select(func.count()).where(AITask.status == AIJobStatus.QUEUED)
    queued_count = service.session.exec(stmt_queued).one()

    # Count processing tasks
    stmt_processing = select(func.count()).where(
        AITask.status == AIJobStatus.PROCESSING
    )
    processing_count = service.session.exec(stmt_processing).one()

    # Count completed tasks in last 24 hours
    cutoff_time = datetime.now() - timedelta(hours=24)
    stmt_completed = select(func.count()).where(
        AITask.status == AIJobStatus.COMPLETED, AITask.completed_at >= cutoff_time
    )
    completed_count = service.session.exec(stmt_completed).one()

    return TaskQueueHealthResponse(
        total_queued=queued_count or 0,
        total_processing=processing_count or 0,
        total_completed=completed_count or 0,
        scheduler_status="running",
    )


@router.get("/tasks/{task_id}", response_model=AITaskResponse)
async def get_task_status(
    task_id: int,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> AITaskResponse:
    """Get status of an AI generation task.

    Useful for polling long-running background generation jobs and
    retrieving results once processing is complete.
    """
    from app.models.ai_provider import AITask

    task = service.session.get(AITask, task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    # Verify ownership
    if task.user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this task",
        )

    return AITaskResponse(
        id=task.id,
        user_id=task.user_id,
        task_type=task.task_type,
        status=task.status.value if hasattr(task.status, "value") else str(task.status),
        parameters_json=task.parameters_json,
        result_week_plan_id=task.result_week_plan_id,
        result_meal_id=task.result_meal_id,
        error_message=task.error_message,
        provider_used=task.provider_used.value
        if hasattr(task.provider_used, "value")
        else str(task.provider_used),
        raw_response=task.raw_response,
        created_at=task.created_at,
        started_at=task.started_at,
        completed_at=task.completed_at,
    )


# -----------------------------------------------------------------------------
# Two-Step Workflow Endpoints - Async Job Version
# -----------------------------------------------------------------------------


@router.post("/plans/generate-titles-only", response_model=dict)
async def generate_weekly_plan_titles_only(
    request: WeeklyPlanGenerateTitlesOnlyRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Generate weekly plan with meal titles only (no recipe details).

    This is the first step of the two-step workflow. Returns immediately with
    a task_id that can be polled for completion status. The actual generation
    happens in the background via the job scheduler.

    Use the approve-meal endpoint afterward to fill in full recipe details using
    MCP search for real recipes from the web.

    Response: {task_id, status: "queued", message}
    """
    try:
        # Resolve modifier IDs → text strings so the AI can use them directly
        modifier_texts: list[str] = []
        if request.modifier_ids:
            from app.models.plan_modifier import PlanModifier
            from sqlmodel import select as sql_select

            stmt = sql_select(PlanModifier).where(
                PlanModifier.id.in_(request.modifier_ids),  # type: ignore[attr-defined]
                PlanModifier.user_id == current_user_id,
            )
            modifiers = list(service.session.exec(stmt).all())
            modifier_texts = [m.text for m in modifiers if m.text]

        # Queue the job instead of processing synchronously
        task = service.queue_weekly_plan_generation(
            user_id=current_user_id,
            dietary_restrictions=request.dietary_restrictions,
            cuisine_preferences=request.cuisine_preferences,
            include_leftovers=request.include_leftovers,
            leftovers_frequency=request.leftovers_frequency_days,
            leftovers_count=request.leftovers_count,
            favorites_count=request.favorites_count,
            modifier_texts=modifier_texts,
        )

        # Return immediately with task info for polling
        return {
            "success": True,
            "task_id": task.id,
            "status": task.status.value
            if hasattr(task.status, "value")
            else str(task.status),
            "message": "Job queued successfully. Poll /ai-meal-planner/tasks/{task_id} for status.",
        }
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except AIProviderNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"API key required for {e.provider.value}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue meal titles generation: {str(e)}",
        )


@router.post("/plans/commit-and-approve", response_model=dict)
async def commit_and_approve_meal(
    request: CommitAndApproveRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Commit a cached (DB-less) plan to the database and approve one meal slot.

    This is the first-approval action in the commit-and-approve workflow:
    - Parses the AI-generated titles stored in the task's ``raw_response``.
    - Creates WeekPlan + 14 Meal + 14 WeekPlanMeal records atomically.
    - Queues a recipe-generation job for the requested day/slot.

    Returns immediately with the new week_plan_id, the full meals list
    (with real DB IDs), and the approval task_id for polling.

    **Conflict (409)**: returned when another device has already committed a
    plan for the current week.  The client should inform the user and reload.
    """
    try:
        result = service.commit_and_approve_meal(
            user_id=current_user_id,
            task_id=request.task_id,
            day_of_week=request.day_of_week,
            slot=request.slot,
            use_mcp_search=request.use_mcp_search,
            week_start_str=request.week_start,
        )

        # Kick off the approval job immediately (don't wait for the scheduler tick)
        import asyncio as _asyncio
        from app.core.scheduler import get_scheduler as _get_scheduler

        _asyncio.create_task(
            _get_scheduler()._run_approval_with_timeout(
                result["approval_task_id"], current_user_id
            )
        )

        return {
            "success": True,
            "week_plan_id": result["week_plan_id"],
            "meals": result["meals"],
            "approval_task_id": result["approval_task_id"],
            "target_meal_id": result["target_meal_id"],
        }

    except WeekPlanAlreadyExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A week plan for this week already exists (ID: {e.week_plan_id}). "
                "Another device may have saved a plan for this week — reload to see it."
            ),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to commit and approve meal: {str(e)}",
        )


@router.post("/meals/{meal_id}/approve", response_model=dict)
async def approve_meal_with_details(
    meal_id: int,
    request: ApproveMealRequest,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Approve a draft meal and fill in recipe details.

    This is the second step of the two-step workflow. When user approves a
    meal slot, this queues a background job to find real recipes via MCP search.

    Returns immediately with a task_id that can be polled for completion status.
    The response includes the task status ("processing").

    The meal status changes from "draft" to "completed" when the job finishes.

    Response: {task_id, status: "processing", message}
    """
    try:
        # Queue the job instead of processing synchronously
        result = service.queue_meal_approval(
            user_id=current_user_id,
            meal_id=meal_id,
            use_mcp_search=request.use_mcp_search,
        )

        task_id = result["task_id"]
        is_existing = not result["created"]

        if not is_existing and task_id is not None:
            # Kick off execution immediately (don't wait for the scheduler tick)
            import asyncio as _asyncio
            from app.core.scheduler import get_scheduler as _get_scheduler

            _asyncio.create_task(
                _get_scheduler()._run_approval_with_timeout(task_id, current_user_id)
            )

        # Return immediately with task info for polling
        return {
            "success": True,
            "task_id": task_id,
            "status": "completed"
            if task_id is None
            else ("queued" if is_existing else "processing"),
            "message": "Meal approval queued. Poll /ai-meal-planner/tasks/{task_id} for status.",
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except UserAIConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your AI provider settings first",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue meal approval: {str(e)}",
        )


@router.post("/meals/{meal_id}/unapprove", response_model=dict)
async def unapprove_meal(
    meal_id: int,
    current_user_id: int = Depends(get_current_user),
    service: AIMealPlannerService = Depends(get_ai_service),
) -> dict:
    """Reset a completed/approved meal back to draft for re-generation or reroll.

    Clears all recipe fields so the slot can be rerolled or re-approved.
    """
    try:
        return service.unapprove_meal(meal_id, current_user_id)
    except ValueError as e:
        detail = str(e)
        if "not found" in detail.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=detail,
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
