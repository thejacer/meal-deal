"""Background scheduler for automated AI meal plan generation."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlmodel import select

from app.core.db import get_session_context_manager
from app.models.ai_provider import AIJobStatus, AITask, UserAIConfig
from app.models.week_plan import WeekPlan

logger = logging.getLogger(__name__)


class AIMealScheduler:
    """Background scheduler for automated meal plan generation."""

    def __init__(self, scheduler: Optional[AsyncIOScheduler] = None) -> None:
        """Initialize the scheduler.

        Args:
            scheduler: Optional custom scheduler instance (for testing).
        """
        self.scheduler = scheduler or AsyncIOScheduler()
        self._jobs_setup = False
        # Observable state for the frontend status endpoint
        self.last_check_at: Optional[datetime] = None
        self.last_check_users: int = 0
        self.last_check_tasks_queued: int = 0
        self.last_check_error: Optional[str] = None

    def setup_scheduler(self) -> None:
        """Set up Sunday morning job for auto-generation."""
        if self._jobs_setup:
            return

        # Fixed schedule: Every Sunday at 07:00 UTC (~1-2am CST depending on DST)
        self.scheduler.add_job(
            self._check_and_generate_scheduled_plans,
            trigger="cron",
            day_of_week="sun",
            hour=7,
            id="scheduled_meal_generation",
            name="Weekly auto-generation (Sunday 07:00 UTC)",
            replace_existing=True,
        )

        # Keep task processing job (runs every minute)
        self.scheduler.add_job(
            self.process_pending_tasks,
            trigger="interval",
            seconds=60,
            id="process_pending_ai_tasks",
            name="Process pending AI tasks",
            replace_existing=True,
        )

        self._jobs_setup = True
        logger.info("AI meal scheduler initialized (weekly Sunday generation)")

    async def _check_and_generate_scheduled_plans(self) -> None:
        """Query users with auto-generation enabled and trigger weekly plans.

        Processes multiple users sequentially, using last-used settings from
        WeekPlan.modifiers_snapshot JSON or falling back to user config defaults.
        """
        logger.info("Running weekly auto-generation check...")

        try:
            # Query users where auto_generation_enabled=True
            with get_session_context_manager() as session:
                configs = (
                    session.exec(
                        select(UserAIConfig).where(
                            UserAIConfig.auto_generation_enabled.is_(True)  # type: ignore[attr-defined]
                        )
                    ).all()
                    or []
                )

                user_configs = [
                    (int(cfg.user_id), cfg)  # type: ignore[arg-type]
                    for cfg in configs
                    if cfg.user_id is not None
                ]

                self.last_check_at = datetime.now(timezone.utc)
                self.last_check_users = len(user_configs)
                self.last_check_error = None

            # Process users sequentially
            tasks_queued = 0
            for user_id, config in user_configs:
                try:
                    task = await self._trigger_auto_generation_for_user(user_id, config)
                    if task is not None:
                        tasks_queued += 1
                except Exception as user_err:
                    logger.error(
                        f"Failed to trigger generation for user {user_id}: {user_err}"
                    )

            self.last_check_tasks_queued = tasks_queued
            logger.info(
                f"Queued {tasks_queued} auto-generation tasks for "
                f"{len(user_configs)} enabled users"
            )

        except Exception as e:
            logger.error(f"Error in weekly generation check: {e}")
            self.last_check_at = datetime.now(timezone.utc)
            self.last_check_error = str(e)

    async def _trigger_auto_generation_for_user(
        self, user_id: int, config: UserAIConfig
    ) -> Optional[AITask]:
        """Trigger auto-generation using last-used or default settings.

        Resolves modifiers from most recent WeekPlan.modifiers_snapshot JSON,
        falls back to recently created PlanModifiers if no history exists.
        """
        try:
            with get_session_context_manager() as session:
                # Step 1: Try to get last-used settings from most recent WeekPlan
                last_plan = session.exec(
                    select(WeekPlan)
                    .where(WeekPlan.user_id == user_id)
                    .order_by(WeekPlan.created_at.desc())  # type: ignore[union-attr]
                    .limit(1)
                ).first()

                if last_plan and last_plan.modifiers_snapshot:
                    try:
                        snapshot = json.loads(last_plan.modifiers_snapshot)
                        leftovers_count = snapshot.get(
                            "leftovers_count", config.auto_gen_leftovers_count
                        )
                        favorites_count = snapshot.get(
                            "favorites_count", config.auto_gen_favorites_count
                        )
                        modifier_texts = snapshot.get("modifier_texts", [])
                    except json.JSONDecodeError:
                        leftovers_count = config.auto_gen_leftovers_count
                        favorites_count = config.auto_gen_favorites_count
                        modifier_texts = []
                else:
                    # Step 2: Fallback - use user config defaults
                    leftovers_count = config.auto_gen_leftovers_count
                    favorites_count = config.auto_gen_favorites_count

                    # Query recently created modifiers (last 7 days, top 5)
                    from app.models.plan_modifier import PlanModifier

                    recent_mods = session.exec(
                        select(PlanModifier)
                        .where(PlanModifier.user_id == user_id)
                        .order_by(
                            PlanModifier.created_at.desc()  # type: ignore[union-attr]
                        )
                        .limit(5)
                    ).all()
                    modifier_texts = [m.text for m in recent_mods if m.text]

                # Build parameters
                parameters = {
                    "dietary_restrictions": [],
                    "cuisine_preferences": [],
                    "include_leftovers": leftovers_count > 0,
                    "leftovers_count": leftovers_count,
                    "favorites_count": favorites_count,
                    "modifier_texts": modifier_texts,
                    "auto_approve": config.auto_gen_auto_approve,
                    "config_snapshot": {
                        "preferred_provider": config.preferred_provider.value,
                        "temperature": config.temperature,
                        "max_tokens": config.max_tokens,
                    },
                }

                # Create task
                task = AITask(
                    user_id=user_id,
                    task_type="weekly_plan_titles_only",
                    status=AIJobStatus.QUEUED,
                    parameters_json=json.dumps(parameters),
                )
                session.add(task)
                session.commit()
                session.refresh(task)

                logger.info(
                    f"Auto-generation task {task.id} queued for user {user_id} "
                    f"(leftovers={leftovers_count}, favorites={favorites_count})"
                )

                # Trigger execution
                await self._run_title_generation_with_timeout(
                    int(task.id), int(user_id)
                )

                return task

        except Exception as e:
            logger.error(f"Error triggering auto-generation for user {user_id}: {e}")
            return None

    def add_title_generation_job(
        self,
        task_id: int,
        user_id: int,
        dietary_restrictions: list | None = None,  # noqa: ARG002
        cuisine_preferences: list | None = None,  # noqa: ARG002
        include_leftovers: bool = False,  # noqa: ARG002
        leftovers_frequency: int | None = None,  # noqa: ARG002
    ) -> str:
        """Add a weekly plan title generation job to the scheduler."""
        logger.info(f"Scheduled title generation job registered (task_id={task_id})")
        return f"title_gen_{task_id}"

    def add_approval_job(
        self,
        task_id: int,
        user_id: int,  # noqa: ARG002
        meal_id: int,  # noqa: ARG002
        use_mcp_search: bool = True,  # noqa: ARG002
    ) -> str:
        """Add a meal approval job to the scheduler."""
        logger.info(f"Scheduled approval job registered (task_id={task_id})")
        asyncio.create_task(self._run_approval_with_timeout(task_id, user_id))
        return f"approval_{task_id}"

    async def _run_title_generation_with_timeout(
        self, task_id: int, user_id: int
    ) -> None:
        """Run title generation job with 1800s timeout handling."""
        JOB_TIMEOUT_SECONDS = 1800

        try:
            from app.services.ai_meal_planner import AIMealPlannerService

            # Read task + mark PROCESSING (short-lived session)
            with get_session_context_manager() as session:
                task = session.get(AITask, task_id)
                if not task or task.user_id != user_id:
                    logger.error(f"Task {task_id} not found or wrong user")
                    return
                if task.status not in (AIJobStatus.QUEUED, AIJobStatus.PROCESSING):
                    logger.warning(
                        f"Task {task_id} already in status {task.status}, skipping"
                    )
                    return
                params = json.loads(task.parameters_json or "{}")
                task.status = AIJobStatus.PROCESSING
                task.started_at = datetime.now(timezone.utc)
                session.add(task)

            # Re-check task is still PROCESSING before making the (potentially long)
            # AI call. This catches tasks cancelled via DB while this coroutine was
            # waiting in the event loop (e.g. replaced by a newer generation request).
            with get_session_context_manager() as session:
                current = session.get(AITask, task_id)
                if not current or current.status != AIJobStatus.PROCESSING:
                    logger.info(
                        f"Task {task_id} was cancelled before AI call started, aborting"
                    )
                    return

            # Run the AI call (no session held open)
            with get_session_context_manager() as session:
                service = AIMealPlannerService(session)
                await asyncio.wait_for(
                    service._process_title_generation_job(task_id, user_id, params),
                    timeout=JOB_TIMEOUT_SECONDS,
                )

            logger.info(f"Title generation job {task_id} completed successfully")

        except asyncio.TimeoutError:
            logger.error(
                f"Title generation job {task_id} timed out after {JOB_TIMEOUT_SECONDS}s"
            )
            with get_session_context_manager() as session:
                task = session.get(AITask, task_id)
                if task and task.user_id == user_id:
                    task.status = AIJobStatus.FAILED
                    task.error_message = (
                        f"AI model took too long to respond (>{JOB_TIMEOUT_SECONDS}s). "
                        "Try again — if using a large local model, it may be under load."
                    )
                    task.completed_at = datetime.now(timezone.utc)
                    session.add(task)

        except Exception as e:
            logger.error(f"Title generation job {task_id} failed with error: {e}")

    async def _run_approval_with_timeout(self, task_id: int, user_id: int) -> None:
        """Run approval job with 1800s timeout handling."""
        JOB_TIMEOUT_SECONDS = 1800

        try:
            from app.services.ai_meal_planner import AIMealPlannerService

            # Read task params + mark PROCESSING (short-lived session)
            with get_session_context_manager() as session:
                task = session.get(AITask, task_id)
                if not task or task.user_id != user_id:
                    logger.error(f"Approval task {task_id} not found or wrong user")
                    return
                if task.status not in (AIJobStatus.QUEUED, AIJobStatus.PROCESSING):
                    logger.warning(
                        f"Approval task {task_id} already in status "
                        f"{task.status}, skipping"
                    )
                    return
                params = json.loads(task.parameters_json or "{}")
                task.status = AIJobStatus.PROCESSING
                task.started_at = datetime.now(timezone.utc)
                session.add(task)

            # Run the AI call
            with get_session_context_manager() as session:
                service = AIMealPlannerService(session)
                await asyncio.wait_for(
                    service._process_approval_job(task_id, user_id, params),
                    timeout=JOB_TIMEOUT_SECONDS,
                )

            logger.info(f"Approval job {task_id} completed successfully")

        except asyncio.TimeoutError:
            logger.error(
                f"Approval job {task_id} timed out after {JOB_TIMEOUT_SECONDS}s"
            )
            with get_session_context_manager() as session:
                task = session.get(AITask, task_id)
                if task and task.user_id == user_id:
                    task.status = AIJobStatus.FAILED
                    task.error_message = (
                        f"AI model took too long to respond (>{JOB_TIMEOUT_SECONDS}s). "
                        "Try again — if using a large local model, it may be under load."
                    )
                    task.completed_at = datetime.now(timezone.utc)
                    session.add(task)

        except Exception as e:
            logger.error(f"Approval job {task_id} failed with error: {e}")

    async def process_pending_tasks(self) -> None:
        """Process all pending and queued AI tasks from scheduler loop."""
        logger.info("Checking for pending AI tasks to process...")

        try:
            with get_session_context_manager() as session:
                statement = select(AITask).where(
                    AITask.status.in_(  # type: ignore[attr-defined]
                        [AIJobStatus.QUEUED, AIJobStatus.PROCESSING]
                    )
                )
                tasks = session.exec(statement).all() or []

                # Snapshot IDs before closing the session
                pending = [
                    (
                        task.id,
                        task.user_id,
                        task.task_type,
                        task.status,
                        task.started_at,
                    )
                    for task in tasks
                ]

                # Mark timed-out PROCESSING tasks as FAILED while session is open
                for task in tasks:
                    if task.status == AIJobStatus.PROCESSING and task.started_at:
                        started = task.started_at
                        now_cmp = (
                            datetime.now(timezone.utc)
                            if started.tzinfo
                            else datetime.now()
                        )
                        elapsed = (now_cmp - started).total_seconds()
                        if elapsed > 1800:
                            logger.warning(
                                f"Task {task.id} exceeded timeout, marking as failed"
                            )
                            task.status = AIJobStatus.FAILED
                            task.error_message = (
                                "AI model took too long to respond (>1800s). "
                                "Try again — if using a large local model, it may be under load."
                            )
                            task.completed_at = datetime.now(timezone.utc)
                            session.add(task)

                session.commit()

            # Dispatch outside the session so it doesn't stay open across awaits
            for (
                task_id,
                user_id,
                task_type,
                task_status,
                _,
            ) in pending:
                if task_status != AIJobStatus.QUEUED:
                    continue
                if task_id is None or user_id is None:
                    continue
                try:
                    if task_type == "weekly_plan_titles_only":
                        await self._run_title_generation_with_timeout(
                            int(task_id), int(user_id)
                        )
                    elif task_type == "meal_approval":
                        await self._run_approval_with_timeout(
                            int(task_id), int(user_id)
                        )
                except Exception as e:
                    logger.error(f"Failed to process task {task_id}: {e}")

        except Exception as e:
            logger.error(f"Error in pending task processing: {e}")

    async def trigger_now(self) -> dict:
        """Force-fire the auto-generation check immediately.

        Triggers weekly plan generation for all users with
        ``auto_generation_enabled=True`` regardless of the Sunday schedule.

        Returns:
            dict with keys: users_checked (int), task_ids (list[int])
        """
        logger.info("Manual scheduler trigger requested - running auto-generation now")
        task_ids: list[int] = []
        users_checked = 0

        try:
            with get_session_context_manager() as session:
                configs = (
                    session.exec(
                        select(UserAIConfig).where(
                            UserAIConfig.auto_generation_enabled.is_(True)  # type: ignore[attr-defined]
                        )
                    ).all()
                    or []
                )

                user_configs = [
                    (int(cfg.user_id), cfg)  # type: ignore[arg-type]
                    for cfg in configs
                    if cfg.user_id is not None
                ]
                users_checked = len(user_configs)

                for user_id, config in user_configs:
                    task = await self._trigger_auto_generation_for_user(user_id, config)
                    if task is not None and task.id is not None:
                        task_ids.append(task.id)

        except Exception as e:
            self.last_check_at = datetime.now(timezone.utc)
            self.last_check_error = str(e)
            logger.error(f"Manual trigger failed: {e}")
            raise

        # Record activity so the status endpoint reflects this trigger
        self.last_check_at = datetime.now(timezone.utc)
        self.last_check_users = users_checked
        self.last_check_tasks_queued = len(task_ids)
        self.last_check_error = None

        return {"users_checked": users_checked, "task_ids": task_ids}

    async def trigger_test(self) -> dict:
        """Run a quick AI hello-world test for every auto-generation enabled user.

        Calls test_ai_connection instead of full meal generation so we can
        verify the scheduler --> AI path in seconds rather than minutes.

        Returns:
            dict with keys: users_checked (int), results (list[dict])
        """
        logger.info("Scheduler AI test requested")
        results: list[dict] = []
        users_checked = 0

        try:
            with get_session_context_manager() as session:
                configs = (
                    session.exec(
                        select(UserAIConfig).where(
                            UserAIConfig.auto_generation_enabled.is_(True)  # type: ignore[attr-defined]
                        )
                    ).all()
                    or []
                )

                user_configs = [
                    (int(cfg.user_id), cfg)  # type: ignore[arg-type]
                    for cfg in configs
                    if cfg.user_id is not None
                ]
                users_checked = len(user_configs)
                user_ids = [uid for uid, _ in user_configs]

        except Exception as e:
            logger.error(f"Scheduler test failed: {e}")
            raise

        for user_id in user_ids:
            try:
                from app.services.ai_meal_planner import AIMealPlannerService

                with get_session_context_manager() as session:
                    service = AIMealPlannerService(session)
                    result = await service.test_ai_connection(user_id)
                    logger.info(
                        f"Scheduler test for user {user_id}: "
                        f"provider={result['provider']} seed={result['seed']} "
                        f"response={result['response']!r}"
                    )
                    results.append({"user_id": user_id, **result})
            except Exception as e:
                logger.error(f"Scheduler test failed for user {user_id}: {e}")
                results.append({"user_id": user_id, "success": False, "error": str(e)})

        return {"users_checked": users_checked, "results": results}

    def start(self) -> None:
        """Start the scheduler."""
        if not self._jobs_setup:
            self.setup_scheduler()

        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("AI meal scheduler started")

    def shutdown(self) -> None:
        """Shutdown the scheduler gracefully."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("AI meal scheduler shut down")


# Singleton scheduler instance for use in main.py
_scheduler_instance: Optional[AIMealScheduler] = None


def get_scheduler() -> AIMealScheduler:
    """Get the global scheduler instance."""
    global _scheduler_instance  # noqa: PLW0603
    if _scheduler_instance is None:
        _scheduler_instance = AIMealScheduler()
    return _scheduler_instance
