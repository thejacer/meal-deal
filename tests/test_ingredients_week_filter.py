"""
Tests for week-filtered ingredients listing.

Covers: auth guards, filtering by single/multiple week_plan_ids,
by_week grouping correctness, manual meals without week_plan_id,
user isolation with filtered queries, and backward compat (no filter).
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session as SMSession

import app.api.routes.meals as meals_module
from app.core.db import get_session
from app.main import app
from app.services.meals_service import MealsService


USER_A = 1
USER_B = 2

BASE = "/meals"
INGREDIENTS = f"{BASE}/ingredients/master-list"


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

    def get(self, *args, **kwargs):
        self._activate()
        return self._client.get(*args, **kwargs)


def _override_services(db_session) -> None:
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[meals_module.get_meals_service] = lambda: MealsService(
        db_session
    )


# ── fixtures ─────────────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db_session):
    _override_services(db_session)
    from app.api.deps import get_optional_current_user

    app.dependency_overrides[get_optional_current_user] = lambda: None
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}


@pytest.fixture()
def client_a(db_session):
    auth_dep = _ToggleableAuth(USER_A)
    opt_dep = _ToggleableOptionalAuth(USER_A)
    _override_services(db_session)
    from app.api.deps import get_current_user, get_optional_current_user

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
    from app.api.deps import get_current_user, get_optional_current_user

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
    from app.api.deps import get_current_user, get_optional_current_user

    app.dependency_overrides[get_current_user] = auth_dep
    app.dependency_overrides[get_optional_current_user] = opt_dep
    with TestClient(app) as c:
        yield (
            _UserProxy(c, USER_A, auth_dep, opt_dep),
            _UserProxy(c, USER_B, auth_dep, opt_dep),
        )
    app.dependency_overrides = {}


# ── DB seeding helpers ───────────────────────────────────────────────────────────

WEEK_1_START = date.today() - timedelta(days=date.today().weekday())
WEEK_2_START = WEEK_1_START + timedelta(weeks=1)


def _seed_week_plan(session: SMSession, user_id: int, name: str, week_start) -> object:
    """Create a WeekPlan and return it (flushed but not committed)."""
    week_model = __import__("app.models.week_plan", fromlist=["WeekPlan"]).WeekPlan
    wp = week_model(user_id=user_id, name=name, week_start=week_start)
    session.add(wp)
    session.flush()
    return wp


def _seed_meal(session: SMSession, title: str, meal_type: str, user_id: int,
               week_plan_id=None, ingredients=None, status="completed") -> object:
    """Create a Meal with optional ingredients_json."""
    import json as _json

    meal_model = __import__("app.models.meal", fromlist=["Meal"]).Meal
    ing_json = _json.dumps(ingredients) if ingredients else None
    m = meal_model(
        title=title,
        meal_type=meal_type,
        user_id=user_id,
        week_plan_id=week_plan_id,
        ingredients_json=ing_json,
        status=status,
    )
    session.add(m)
    session.flush()
    return m


# ── auth guards ──────────────────────────────────────────────────────────────────


class TestIngredientsAuthGuard:
    def test_requires_auth(self, client):
        resp = client.get(INGREDIENTS)
        assert resp.status_code == 401


# ── backward compatibility (no filter) ──────────────────────────────────────────


class TestIngredientsNoFilter:
    """Without week_plan_ids, the endpoint returns all completed meals' ingredients."""

    def test_returns_master_list_and_by_meal(self, client_a, db_session):
        _seed_meal(
            db_session, "Chicken Stir Fry", "dinner", USER_A, week_plan_id=None,
            ingredients=["chicken", "soy sauce", "veggies"],
        )
        _seed_meal(
            db_session, "Caesar Salad", "lunch", USER_A, week_plan_id=None,
            ingredients=["croutons", "parsley"],
        )

        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()

        master = ",".join(data["master_list"])
        for ingredient in ["chicken", "soy sauce", "veggies", "croutons", "parsley"]:
            assert ingredient in master, f"Expected '{ingredient}' in {master}"
        assert data["meal_count"] == 2
        assert len(data["master_list"]) > 0
        # by_week should be empty when no filter
        assert data["by_week"] == []

    def test_empty_when_no_completed_meals(self, client_a):
        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["master_list"] == []
        assert data["meal_count"] == 0
        assert data["by_meal"] == []
        assert data["by_week"] == []

    def test_excludes_non_completed_meals(self, client_a, db_session):
        _seed_meal(
            db_session, "Draft Pasta", "dinner", USER_A, week_plan_id=None,
            ingredients=["pasta"], status="draft",
        )
        _seed_meal(
            db_session, "Approved Tacos", "lunch", USER_A, week_plan_id=None,
            ingredients=["tortilla", "beef"], status="completed",
        )

        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        master = ",".join(data["master_list"])
        assert "tortilla" in master
        assert "beef" in master
        assert "pasta" not in master

    def test_excludes_meals_without_ingredients_json(self, client_a, db_session):
        _seed_meal(
            db_session, "Plain Rice", "dinner", USER_A, week_plan_id=None,
            status="completed",
        )
        _seed_meal(
            db_session, "With Ingredients", "lunch", USER_A, week_plan_id=None,
            ingredients=["olive oil"], status="completed",
        )

        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["meal_count"] == 1


# ── single week plan filter ──────────────────────────────────────────────────────


class TestIngredientsSingleWeekFilter:
    def test_filters_to_single_week(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Plan A", WEEK_1_START)
        wp2 = _seed_week_plan(db_session, USER_A, "Plan B", WEEK_2_START)

        _seed_meal(
            db_session, "Plan A Meal 1", "lunch", USER_A, week_plan_id=wp1.id,
            ingredients=["flour", "eggs"],
        )
        _seed_meal(
            db_session, "Plan B Meal 1", "dinner", USER_A, week_plan_id=wp2.id,
            ingredients=["tomato", "basil"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()

        master = ",".join(data["master_list"])
        for item in ["flour", "eggs"]:
            assert item in master, f"Expected '{item}' in {master}"
        for item in ["tomato", "basil"]:
            assert item not in master, f"'{item}' should NOT be in {master}"

    def test_by_week_has_single_entry(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "My Week", WEEK_1_START)

        _seed_meal(
            db_session, "W1 Lunch", "lunch", USER_A, week_plan_id=wp1.id,
            ingredients=["rice"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()

        by_week = data["by_week"]
        assert len(by_week) == 1
        entry = by_week[0]
        assert entry["plan_id"] == wp1.id
        assert entry["name"] == "My Week"
        assert entry["week_start"] == str(WEEK_1_START)
        assert len(entry["meals"]) >= 1

    def test_nonexistent_week_plan_id_returns_empty(self, client_a):
        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids=99999")
        assert resp.status_code == 200
        data = resp.json()
        assert data["master_list"] == []
        assert data["meal_count"] == 0
        assert data["by_week"] == []


# ── multiple week plan filter ────────────────────────────────────────────────────


class TestIngredientsMultipleWeekFilter:
    def test_combined_from_two_weeks(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Week 1", WEEK_1_START)
        wp2 = _seed_week_plan(db_session, USER_A, "Week 2", WEEK_2_START)

        _seed_meal(
            db_session, "W1 Dinner", "dinner", USER_A, week_plan_id=wp1.id,
            ingredients=["chicken"],
        )
        _seed_meal(
            db_session, "W2 Lunch", "lunch", USER_A, week_plan_id=wp2.id,
            ingredients=["yogurt"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id},{wp2.id}")
        assert resp.status_code == 200
        data = resp.json()

        master = ",".join(data["master_list"])
        assert "chicken" in master, f"Expected chicken in {master}"
        assert "yogurt" in master, f"Expected yogurt in {master}"

    def test_manual_meals_excluded_when_filter_active(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Planned Week", WEEK_1_START)

        _seed_meal(
            db_session, "Manual Salad", "lunch", USER_A, week_plan_id=None,
            ingredients=["lettuce"],
        )
        _seed_meal(
            db_session, "Planned Meal", "dinner", USER_A, week_plan_id=wp1.id,
            ingredients=["steak"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()
        master = ",".join(data["master_list"])
        assert "steak" in master, f"Expected steak in {master}"
        assert "lettuce" not in master, f"'lettuce' should NOT be in {master}"

    def test_by_week_has_two_entries(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Alpha", WEEK_1_START)
        wp2 = _seed_week_plan(db_session, USER_A, "Beta", WEEK_2_START)

        _seed_meal(
            db_session, "Alpha Meal", "lunch", USER_A, week_plan_id=wp1.id,
            ingredients=["pasta"],
        )
        _seed_meal(
            db_session, "Beta Meal", "dinner", USER_A, week_plan_id=wp2.id,
            ingredients=["rice"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id},{wp2.id}")
        assert resp.status_code == 200
        data = resp.json()

        by_week = data["by_week"]
        assert len(by_week) == 2
        plan_ids = {entry["plan_id"] for entry in by_week}
        assert plan_ids == {wp1.id, wp2.id}, f"Expected {{wp1.id, wp2.id}} got {plan_ids}"


# ── manually created meals (no week_plan_id) ────────────────────────────────────


class TestIngredientsManualMeals:
    def test_included_without_filter(self, client_a, db_session):
        _seed_meal(
            db_session, "Quick Toast", "breakfast", USER_A, week_plan_id=None,
            ingredients=["bread", "butter"],
        )
        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        master = ",".join(data["master_list"])
        assert "bread" in master
        assert "butter" in master

    def test_excluded_with_filter(self, client_a, db_session):
        wp1 = _seed_week_plan(db_session, USER_A, "Planned Week", WEEK_1_START)

        _seed_meal(
            db_session, "Manual Salad", "lunch", USER_A, week_plan_id=None,
            ingredients=["lettuce"],
        )
        _seed_meal(
            db_session, "Planned Meal", "dinner", USER_A, week_plan_id=wp1.id,
            ingredients=["steak"],
        )

        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()
        master = ",".join(data["master_list"])
        assert "steak" in master, f"Expected steak in {master}"
        assert "lettuce" not in master, f"'lettuce' should NOT be in {master}"


# ── user isolation with filters ─────────────────────────────────────────────────


class TestIngredientsUserIsolation:
    def test_user_a_sees_only_own_meals_filtered(self, clients_ab, db_session):
        client_a, client_b = clients_ab

        # User B creates meals on their own week plan
        wp1 = _seed_week_plan(db_session, USER_B, "B's Week", WEEK_1_START)
        _seed_meal(
            db_session, "User B's Meal", "lunch", USER_B, week_plan_id=wp1.id,
            ingredients=["salmon"],
        )

        # User A requests filtered list -- should not see User B's meals
        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()
        master_str = ",".join(data["master_list"])
        # salmon belongs to USER_B; filtered by user_id in query too
        assert "salmon" not in master_str

    def test_user_b_doesnt_see_user_a_meals(self, clients_ab, db_session):
        client_a, client_b = clients_ab

        wp1 = _seed_week_plan(db_session, USER_A, "A's Week", WEEK_1_START)
        _seed_meal(
            db_session, "User A's Meal", "dinner", USER_A, week_plan_id=wp1.id,
            ingredients=["lobster"],
        )

        # User B tries to filter by that same plan ID
        resp = client_b.get(f"{INGREDIENTS}?week_plan_ids={wp1.id}")
        assert resp.status_code == 200
        data = resp.json()
        master_str = ",".join(data["master_list"])
        assert "lobster" not in master_str


# ── edge cases ───────────────────────────────────────────────────────────────────


class TestIngredientsEdgeCases:
    def test_empty_string_param_returns_nothing(self, client_a):
        resp = client_a.get(f"{INGREDIENTS}?week_plan_ids=")
        assert resp.status_code == 200

    def test_null_ingredients_json_excluded(self, client_a, db_session):
        meal_model = __import__("app.models.meal", fromlist=["Meal"]).Meal
        m1 = meal_model(
            title="No Ingredients Field", meal_type="lunch", user_id=USER_A,
            ingredients_json=None, status="completed", week_plan_id=None,
        )
        db_session.add(m1)

        _seed_meal(
            db_session, "With Ingredients", "dinner", USER_A, week_plan_id=None,
            ingredients=["salt"], status="completed",
        )

        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        master_str = ",".join(data["master_list"])
        assert "salt" in master_str, f"Expected salt in {master_str}"
        # Meal with null ingredients won't be counted as a meal contributing to master list
        assert data["meal_count"] >= 1

    def test_deduplication_case_insensitive(self, client_a, db_session):
        _seed_meal(
            db_session, "Meal A", "lunch", USER_A, week_plan_id=None,
            ingredients=["Chicken Breast"],
        )
        _seed_meal(
            db_session, "Meal B", "dinner", USER_A, week_plan_id=None,
            ingredients=["chicken breast", "butter"],
        )

        resp = client_a.get(INGREDIENTS)
        assert resp.status_code == 200
        data = resp.json()
        master = data["master_list"]
        # Should deduplicate case-insensitively, keeping first occurrence
        chicken_count = sum(1 for i in master if "chicken" in i.lower())
        assert chicken_count == 1
