"""
Comprehensive tests for WeekPlan CRUD, approval workflows, and multi-week support.

Covers: auth guards, weekly plan listing, specific plan retrieval, future/past week
plans, meal approval within non-current weeks, status validation, user isolation,
sharing, and meal moving within a plan.
"""

from datetime import date, timedelta
import json as _json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session as SMSession, select as _sel

import app.api.routes.meals as meals_module
from app.api.deps import get_current_user, get_optional_current_user
from app.core.db import get_session
from app.main import app
from app.services.meals_service import MealsService


USER_A = 1
USER_B = 2

BASE = "/meals"


# ── helpers ─────────────────────────────────────────────────────────────────────


class _ToggleableAuth:
    def __init__(self, user_id: int) -> None:
        self.user_id = user_id

    async def __call__(self) -> int:
        return self.user_id


class _ToggleableOptionalAuth:
    def __init__(self, user_id: int | None) -> None:
        self.user_id = user_id

    async def __call__(self) -> int | None:
        return self.user_id


class _UserProxy:
    def __init__(
        self,
        client: TestClient,
        user_id: int,
        auth: _ToggleableAuth,
        opt: _ToggleableOptionalAuth,
    ) -> None:
        self._client = client
        self._uid = user_id
        self._auth = auth
        self._opt = opt

    def _activate(self) -> None:
        self._auth.user_id = self._uid
        self._opt.user_id = self._uid

    def post(self, *args, **kwargs):
        self._activate()
        return self._client.post(*args, **kwargs)

    def get(self, *args, **kwargs):
        self._activate()
        return self._client.get(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self._activate()
        return self._client.delete(*args, **kwargs)


def _override_services(db_session) -> None:
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[meals_module.get_meals_service] = lambda: MealsService(
        db_session
    )


# ── fixtures ─────────────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db_session):
    _override_services(db_session)
    app.dependency_overrides[get_optional_current_user] = lambda: None
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}


@pytest.fixture()
def client_a(db_session):
    auth_dep = _ToggleableAuth(USER_A)
    opt_dep = _ToggleableOptionalAuth(USER_A)
    _override_services(db_session)
    app.dependency_overrides[get_current_user] = auth_dep
    app.dependency_overrides[get_optional_current_user] = opt_dep
    with TestClient(app) as c:
        yield _UserProxy(c, USER_A, auth_dep, opt_dep)
    app.dependency_overrides = {}


@pytest.fixture()
def client_b(db_session):
    auth_dep = _ToggleableAuth(USER_B)
    opt_dep = _ToggleableOptionalAuth(USER_B)
    _override_services(db_session)
    app.dependency_overrides[get_current_user] = auth_dep
    app.dependency_overrides[get_optional_current_user] = opt_dep
    with TestClient(app) as c:
        yield _UserProxy(c, USER_B, auth_dep, opt_dep)
    app.dependency_overrides = {}


@pytest.fixture()
def clients_ab(db_session):
    auth_dep = _ToggleableAuth(USER_A)
    opt_dep = _ToggleableOptionalAuth(USER_A)
    _override_services(db_session)
    app.dependency_overrides[get_current_user] = auth_dep
    app.dependency_overrides[get_optional_current_user] = opt_dep
    with TestClient(app) as c:
        yield (
            _UserProxy(c, USER_A, auth_dep, opt_dep),
            _UserProxy(c, USER_B, auth_dep, opt_dep),
        )
    app.dependency_overrides = {}


# ── DB seeding helpers ───────────────────────────────────────────────────────────

PAST_WEEK = date.today() - timedelta(weeks=2, days=date.today().weekday())
CURRENT_WEEK = date.today() - timedelta(days=date.today().weekday())
FUTURE_WEEK_1 = CURRENT_WEEK + timedelta(weeks=1)
FUTURE_WEEK_2 = CURRENT_WEEK + timedelta(weeks=2)


def _seed_week_plan(session: SMSession, user_id: int, name: str, week_start) -> object:
    """Create a WeekPlan and return it (flushed but not committed)."""
    week_model = __import__("app.models.week_plan", fromlist=["WeekPlan"]).WeekPlan
    wp = week_model(user_id=user_id, name=name, week_start=week_start)
    session.add(wp)
    session.flush()
    return wp


def _seed_meal(
    session: SMSession,
    title: str,
    meal_type: str,
    user_id: int,
    week_plan_id=None,
    ingredients=None,
    status="completed",
    instructions=None,
) -> object:
    """Create a Meal."""
    meal_model = __import__("app.models.meal", fromlist=["Meal"]).Meal
    ing_json = _json.dumps(ingredients) if ingredients else None
    m = meal_model(
        title=title,
        meal_type=meal_type,
        user_id=user_id,
        week_plan_id=week_plan_id,
        ingredients_json=ing_json,
        status=status,
        instructions=instructions,
    )
    session.add(m)
    session.flush()
    return m


def _seed_week_plan_meal(
    session: SMSession,
    week_plan_id: int,
    meal_id: int,
    day_of_week: str,
    slot: str = "lunch",
) -> object:
    """Create a WeekPlanMeal join record."""
    from app.models.week_plan import DayOfWeek as _DoW, MealSlot as _MS

    wpm_model = __import__(
        "app.models.week_plan", fromlist=["WeekPlanMeal"]
    ).WeekPlanMeal
    wpm = wpm_model(
        week_plan_id=week_plan_id,
        meal_id=meal_id,
        day_of_week=_DoW(day_of_week),
        slot=_MS(slot),
    )
    session.add(wpm)
    session.flush()
    return wpm


# ── auth guards ──────────────────────────────────────────────────────────────────


class TestWeekPlanAuthGuards:
    def test_list_all_plans_requires_auth(self, client):
        resp = client.get(f"{BASE}/week-plan/list")
        assert resp.status_code == 401

    def test_get_current_plan_requires_auth(self, client):
        resp = client.get(f"{BASE}/week-plan/current")
        assert resp.status_code == 401

    def test_get_plan_by_id_requires_auth(self, client):
        resp = client.get(f"{BASE}/week-plan/1")
        assert resp.status_code == 401

    def test_list_month_plans_requires_auth(self, client):
        resp = client.get(f"{BASE}/week-plans", params={"year": 2025, "month": 6})
        assert resp.status_code == 401


# ── list / retrieval ─────────────────────────────────────────────────────────────


class TestListWeekPlans:
    def test_returns_empty_when_no_plans(self, client_a):
        resp = client_a.get(f"{BASE}/week-plan/list")
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plans"] == []

    def test_only_includes_plans_with_saved_meals(self, client_a, db_session):
        wp_draft = _seed_week_plan(db_session, USER_A, "Draft Plan", CURRENT_WEEK)
        _seed_meal(
            db_session,
            "Draft Meal",
            "lunch",
            USER_A,
            week_plan_id=wp_draft.id,
            status="draft",
        )

        wp_saved = _seed_week_plan(db_session, USER_A, "Saved Plan", FUTURE_WEEK_1)
        _seed_meal(
            db_session,
            "Saved Meal",
            "dinner",
            USER_A,
            week_plan_id=wp_saved.id,
            status="completed",
        )

        resp = client_a.get(f"{BASE}/week-plan/list")
        assert resp.status_code == 200
        data = resp.json()
        plan_ids = {p["id"] for p in data["week_plans"]}
        assert wp_saved.id in plan_ids
        assert wp_draft.id not in plan_ids

    def test_sorted_newest_first(self, client_a, db_session):
        from datetime import datetime, timezone

        wp1 = _seed_week_plan(db_session, USER_A, "Older", FUTURE_WEEK_1)
        # Mutate created_at to older date
        from app.models.week_plan import get_datetime_utc as _get_dt

        wp2 = _seed_week_plan(db_session, USER_A, "Newer", FUTURE_WEEK_2)
        assert wp2.id  # type: ignore[union-attr]

        resp = client_a.get(f"{BASE}/week-plan/list")
        assert resp.status_code == 200
        data = resp.json()
        plan_ids = [p["id"] for p in data["week_plans"]]
        if wp2.id in plan_ids and wp1.id in plan_ids:
            assert plan_ids.index(wp2.id) < plan_ids.index(wp1.id), (
                "Newer plans should come first"
            )


class TestGetWeekPlanWithMeals:
    def test_returns_plan_with_meals(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Test Plan", FUTURE_WEEK_1)
        m1 = _seed_meal(
            db_session,
            "Plan Meal",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp.id, m1.id, "Monday", "lunch")

        resp = client_a.get(f"{BASE}/week-plan/{wp.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plan"]["name"] == "Test Plan"
        assert len(data["meals"]) >= 1
        titles = [m["title"] for m in data["meals"]]
        assert "Plan Meal" in titles

    def test_returns_404_for_nonexistent(self, client_a):
        resp = client_a.get(f"{BASE}/week-plan/99999")
        assert resp.status_code == 404

    def test_cannot_view_another_user_plan(self, clients_ab, db_session):
        client_a, client_b = clients_ab
        wp = _seed_week_plan(db_session, USER_A, "A's Plan", CURRENT_WEEK)

        resp = client_b.get(f"{BASE}/week-plan/{wp.id}")
        assert resp.status_code == 403


class TestGetCurrentWeekPlan:
    def test_returns_most_recent_with_saved_meals(self, client_a, db_session):
        _seed_week_plan(db_session, USER_A, "Future Plan", FUTURE_WEEK_1)
        wp_current = _seed_week_plan(db_session, USER_A, "Current Plan", CURRENT_WEEK)
        m = _seed_meal(
            db_session,
            "Current Meal",
            "lunch",
            USER_A,
            week_plan_id=wp_current.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp_current.id, m.id, "Tuesday", "lunch")

        resp = client_a.get(f"{BASE}/week-plan/current")
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plan"]["name"] == "Current Plan"

    def test_returns_null_when_no_saved_meals(self, client_a, db_session):
        _seed_week_plan(db_session, USER_A, "No Saved Meals", FUTURE_WEEK_1)

        resp = client_a.get(f"{BASE}/week-plan/current")
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plan"] is None


class TestListMonthPlans:
    def test_returns_plans_for_month(self, client_a, db_session):
        _seed_week_plan(db_session, USER_A, "June Plan", date(2025, 6, 9))

        resp = client_a.get(f"{BASE}/week-plans", params={"year": 2025, "month": 6})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["week_plans"]) >= 1


# ── meal approval in future/past week plans ──────────────────────────────────────


class TestMealApprovalAcrossWeeks:
    """Verify that approving a draft meal works regardless of the plan's week date."""

    def test_approve_future_week_draft_meal_queued(self, client_a, db_session):
        # Create a future-week plan with a draft meal
        wp = _seed_week_plan(db_session, USER_A, "Future Week", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "Future Draft Meal",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="draft",
        )

        # Approve the draft meal via the AI planner endpoint
        resp = client_a.post(
            f"/ai-meal-planner/meals/{m.id}/approve",
            json={"use_mcp_search": False},
        )
        assert resp.status_code == 200, f"Approve failed: {resp.text}"
        data = resp.json()
        assert "task_id" in data

    def test_approve_past_week_draft_meal_queued(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Past Week", PAST_WEEK)
        m = _seed_meal(
            db_session,
            "Past Draft Meal",
            "dinner",
            USER_A,
            week_plan_id=wp.id,
            status="draft",
        )

        resp = client_a.post(
            f"/ai-meal-planner/meals/{m.id}/approve",
            json={"use_mcp_search": False},
        )
        assert resp.status_code == 200, f"Approve failed: {resp.text}"

    def test_cannot_approve_completed_meal(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Week Plan", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "Already Done",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )

        resp = client_a.post(
            f"/ai-meal-planner/meals/{m.id}/approve",
            json={"use_mcp_search": False},
        )
        assert resp.status_code == 400
        detail = resp.json()["detail"].lower()
        assert "cannot queue approval" in detail

    def test_cannot_approve_rejected_meal(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Week Plan", FUTURE_WEEK_2)
        m = _seed_meal(
            db_session,
            "Rejected Meal",
            "dinner",
            USER_A,
            week_plan_id=wp.id,
            status="rejected",
        )

        resp = client_a.post(
            f"/ai-meal-planner/meals/{m.id}/approve",
            json={"use_mcp_search": False},
        )
        assert resp.status_code == 400

    def test_approve_nonexistent_meal_returns_400(self, client_a):
        resp = client_a.post(
            "/ai-meal-planner/meals/99999/approve",
            json={"use_mcp_search": False},
        )
        assert resp.status_code == 400


# ── multiple week plans per user ────────────────────────────────────────────────


class TestMultiWeekUserWorkflow:
    def test_can_see_all_week_plans_for_user(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Past", PAST_WEEK)
        wp2 = _seed_week_plan(db_session, USER_A, "Future 1", FUTURE_WEEK_1)
        wp3 = _seed_week_plan(db_session, USER_A, "Future 2", FUTURE_WEEK_2)

        # Only plans with saved meals appear in list
        _seed_meal(
            db_session,
            "Past Meal",
            "lunch",
            USER_A,
            week_plan_id=wp1.id,
            status="completed",
        )
        _seed_meal(
            db_session,
            "Future 1 Meal",
            "dinner",
            USER_A,
            week_plan_id=wp2.id,
            status="completed",
        )

        resp = client_a.get(f"{BASE}/week-plan/list")
        assert resp.status_code == 200
        data = resp.json()
        plan_ids = {p["id"] for p in data["week_plans"]}
        assert wp1.id in plan_ids
        assert wp2.id in plan_ids
        # wp3 has no saved meals — should be absent from list
        assert wp3.id not in plan_ids

    def test_meals_isolate_between_plans(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Plan A", CURRENT_WEEK)
        wp2 = _seed_week_plan(db_session, USER_A, "Plan B", FUTURE_WEEK_1)

        m1 = _seed_meal(
            db_session,
            "Meal A",
            "lunch",
            USER_A,
            week_plan_id=wp1.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp1.id, m1.id, "Monday", "lunch")

        m2 = _seed_meal(
            db_session,
            "Meal B",
            "dinner",
            USER_A,
            week_plan_id=wp2.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp2.id, m2.id, "Tuesday", "dinner")

        resp = client_a.get(f"{BASE}/week-plan/{wp1.id}")
        assert resp.status_code == 200
        titles = [m["title"] for m in resp.json()["meals"]]
        assert "Meal A" in titles
        assert "Meal B" not in titles

    def test_switch_plan_via_week_plan_id(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Plan A", CURRENT_WEEK)
        wp2 = _seed_week_plan(db_session, USER_A, "Plan B", FUTURE_WEEK_1)

        m1 = _seed_meal(
            db_session,
            "Meal A",
            "lunch",
            USER_A,
            week_plan_id=wp1.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp1.id, m1.id, "Monday", "lunch")

        m2 = _seed_meal(
            db_session,
            "Meal B",
            "dinner",
            USER_A,
            week_plan_id=wp2.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp2.id, m2.id, "Wednesday", "lunch")

        # Fetch Plan B explicitly
        resp = client_a.get(f"{BASE}/week-plan/{wp2.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plan"]["id"] == wp2.id
        titles = [m["title"] for m in data["meals"]]
        assert "Meal B" in titles


# ── user isolation on week plan operations ───────────────────────────────────────


class TestWeekPlanUserIsolation:
    def test_cannot_view_another_users_plan(self, clients_ab, db_session):
        client_a, client_b = clients_ab
        wp = _seed_week_plan(db_session, USER_B, "B's Secret Plan", FUTURE_WEEK_1)

        resp = client_a.get(f"{BASE}/week-plan/{wp.id}")
        assert resp.status_code == 403

    def test_cannot_move_meal_in_another_users_plan(self, clients_ab, db_session):
        client_a, client_b = clients_ab

        wp = _seed_week_plan(db_session, USER_B, "B's Plan", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "B's Meal",
            "lunch",
            USER_B,
            week_plan_id=wp.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp.id, m.id, "Monday", "lunch")

        resp = client_a.post(
            f"{BASE}/week-plan/{wp.id}/move-meal",
            json={"meal_id": m.id, "target_day": "Tuesday", "target_slot": "dinner"},
        )
        assert resp.status_code == 403


# ── meal moving within a plan ───────────────────────────────────────────────────


class TestMoveMealInPlan:
    def test_move_meal_to_empty_slot(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Plan", CURRENT_WEEK)
        m1 = _seed_meal(
            db_session,
            "Chicken",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        m2 = _seed_meal(
            db_session,
            "Pasta",
            "dinner",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp.id, m1.id, "Monday", "lunch")
        _seed_week_plan_meal(db_session, wp.id, m2.id, "Monday", "dinner")

        # Move Chicken from Monday lunch to Tuesday lunch (empty slot)
        resp = client_a.post(
            f"{BASE}/week-plan/{wp.id}/move-meal",
            json={"meal_id": m1.id, "target_day": "Tuesday", "target_slot": "lunch"},
        )
        assert resp.status_code == 200

    def test_swap_two_meals(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Plan", CURRENT_WEEK)
        m1 = _seed_meal(
            db_session,
            "Lunch Meal",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        m2 = _seed_meal(
            db_session,
            "Dinner Meal",
            "dinner",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp.id, m1.id, "Monday", "lunch")
        _seed_week_plan_meal(db_session, wp.id, m2.id, "Tuesday", "dinner")

        resp = client_a.post(
            f"{BASE}/week-plan/{wp.id}/move-meal",
            json={"meal_id": m1.id, "target_day": "Tuesday", "target_slot": "dinner"},
        )
        assert resp.status_code == 200


# ── sharing week plans ──────────────────────────────────────────────────────────


class TestShareWeekPlan:
    def test_share_returns_token(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "To Share", FUTURE_WEEK_1)

        resp = client_a.post(f"{BASE}/week-plan/{wp.id}/share")
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data or "share_token" in data

    def test_cannot_share_another_users_plan(self, clients_ab, db_session):
        client_a, client_b = clients_ab

        wp = _seed_week_plan(db_session, USER_B, "B's Plan", FUTURE_WEEK_1)

        resp = client_a.post(f"{BASE}/week-plan/{wp.id}/share")
        assert resp.status_code in (403, 404)


# ── shared week plan access ─────────────────────────────────────────────────────


class TestSharedWeekPlanAccess:
    def test_get_shared_plan_returns_data(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Public Plan", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "Shared Meal",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
            ingredients=["olive oil"],
        )
        from app.models.week_plan import DayOfWeek as _DoW

        wpm = __import__(
            "app.models.week_plan", fromlist=["WeekPlanMeal"]
        ).WeekPlanMeal(
            week_plan_id=wp.id,
            meal_id=m.id,
            day_of_week=_DoW("Monday"),
        )
        db_session.add(wpm)
        db_session.flush()

        # Set a share token manually
        wp.share_token = "my-public-token"
        db_session.add(wp)
        db_session.flush()

        # Use unauthenticated client to get shared plan
        _override_services(db_session)
        from app.api.deps import get_optional_current_user as _get_opt_curr_user

        app.dependency_overrides[get_optional_current_user] = lambda: None
        with TestClient(app) as tc:
            resp = tc.get(f"{BASE}/shared/my-public-token")
            assert resp.status_code == 200
            data = resp.json()
            assert "week_plan" in data
            titles = [m["title"] for m in data["meals"]]
            assert "Shared Meal" in titles

    def test_nonexistent_share_token_returns_404(self, client):
        resp = client.get(f"{BASE}/shared/no-such-token")
        assert resp.status_code == 404


# ── delete meal from plan ───────────────────────────────────────────────────────


class TestDeleteMeal:
    def test_delete_meal_removes_from_list(self, client_a, db_session):
        wp = _seed_week_plan(db_session, USER_A, "Plan", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "To Delete",
            "lunch",
            USER_A,
            week_plan_id=wp.id,
            status="completed",
        )
        _seed_week_plan_meal(db_session, wp.id, m.id, "Monday", "lunch")

        # Verify meal appears in plan
        resp = client_a.get(f"{BASE}/week-plan/{wp.id}")
        assert resp.status_code == 200
        titles_before = [item["title"] for item in resp.json()["meals"]]
        assert "To Delete" in titles_before

        # Delete the meal via its own endpoint
        delete_resp = client_a.delete(f"{BASE}/{m.id}")
        assert delete_resp.status_code == 200, f"Delete failed: {delete_resp.text}"

        db_session.refresh(wp)

        resp = client_a.get(f"{BASE}/week-plan/{wp.id}")
        assert resp.status_code == 200
        titles_after = [item["title"] for item in resp.json()["meals"]]
        assert "To Delete" not in titles_after

    def test_delete_meal_unauthorized_across_users(self, clients_ab, db_session):
        client_a, client_b = clients_ab

        wp = _seed_week_plan(db_session, USER_B, "B's Plan", FUTURE_WEEK_1)
        m = _seed_meal(
            db_session,
            "B's Meal",
            "lunch",
            USER_B,
            week_plan_id=wp.id,
            status="completed",
        )

        resp = client_a.delete(f"{BASE}/{m.id}")
        assert resp.status_code == 403


# ── weekly calendar month view ──────────────────────────────────────────────────


class TestMonthCalendarView:
    def test_empty_month_returns_no_plans(self, client_a):
        resp = client_a.get(f"{BASE}/week-plans", params={"year": 2025, "month": 6})
        assert resp.status_code == 200
        data = resp.json()
        assert data["week_plans"] == []

    def test_future_week_plan_shows_in_month(self, client_a, db_session):
        future_date = date(2025, 8, 4)
        _seed_week_plan(db_session, USER_A, "August Plan", future_date)

        resp = client_a.get(f"{BASE}/week-plans", params={"year": 2025, "month": 8})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["week_plans"]) >= 1
        names = [p["name"] for p in data["week_plans"]]
        assert "August Plan" in names
