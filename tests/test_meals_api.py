"""
Integration tests for the Meals API endpoints.

Router prefix is "/meals", route paths are "/meals", "/meals/{id}", etc.
Full paths: /meals/meals, /meals/meals/{id}, /meals/meals/my, etc.
"""

import pytest
from fastapi.testclient import TestClient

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
    """Wraps TestClient; activates the correct user before each request."""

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

    def put(self, *args, **kwargs):
        self._activate()
        return self._client.put(*args, **kwargs)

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
    """Unauthenticated test client."""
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


# ── auth guards ─────────────────────────────────────────────────────────────────


class TestMealsAuthGuards:
    def test_create_requires_auth(self, client):
        resp = client.post(BASE, json={"title": "No Auth", "meal_type": "lunch"})
        assert resp.status_code == 401

    def test_update_requires_auth(self, client):
        resp = client.put(f"{BASE}/1", json={"title": "Updated"})
        assert resp.status_code == 401

    def test_delete_requires_auth(self, client):
        resp = client.delete(f"{BASE}/1")
        assert resp.status_code == 401

    def test_list_public_is_allowed(self, client):
        resp = client.get(BASE)
        assert resp.status_code == 200


# ── create ──────────────────────────────────────────────────────────────────────


class TestCreateMeal:
    def test_create_valid_lunch(self, client_a):
        resp = client_a.post(
            BASE, json={"title": "Chicken Salad", "meal_type": "lunch"}
        )
        assert resp.status_code in (200, 201)
        data = resp.json()
        assert data["title"] == "Chicken Salad"
        assert data["meal_type"] == "lunch"
        assert data["user_id"] == USER_A

    def test_create_valid_dinner(self, client_a):
        resp = client_a.post(BASE, json={"title": "Pasta", "meal_type": "dinner"})
        assert resp.status_code in (200, 201)
        assert resp.json()["meal_type"] == "dinner"

    def test_create_missing_title_rejected(self, client_a):
        resp = client_a.post(BASE, json={"meal_type": "lunch"})
        assert resp.status_code == 422

    def test_create_invalid_meal_type_rejected(self, client_a):
        resp = client_a.post(BASE, json={"title": "Snack", "meal_type": "snack"})
        assert resp.status_code in (400, 422, 500)

    def test_create_empty_title_rejected(self, client_a):
        resp = client_a.post(BASE, json={"title": "   ", "meal_type": "lunch"})
        assert resp.status_code in (400, 422, 500)


# ── read ────────────────────────────────────────────────────────────────────────


class TestGetMeal:
    def test_get_existing_meal(self, client_a):
        created = client_a.post(
            BASE, json={"title": "Tacos", "meal_type": "dinner"}
        ).json()
        resp = client_a.get(f"{BASE}/{created['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == created["id"]

    def test_get_nonexistent_returns_404(self, client_a):
        resp = client_a.get(f"{BASE}/99999")
        assert resp.status_code == 404

    def test_list_returns_paginated_response(self, client_a):
        client_a.post(BASE, json={"title": "Meal 1", "meal_type": "lunch"})
        resp = client_a.get(BASE)
        assert resp.status_code == 200
        assert isinstance(resp.json(), (dict, list))

    def test_my_meals_returns_only_own(self, clients_ab):
        client_a, client_b = clients_ab
        client_a.post(BASE, json={"title": "User A Meal", "meal_type": "lunch"})
        client_b.post(BASE, json={"title": "User B Meal", "meal_type": "dinner"})

        resp = client_a.get(f"{BASE}/my")
        assert resp.status_code == 200
        body = resp.json()
        items = body if isinstance(body, list) else body.get("data", [])
        assert len(items) >= 1
        assert all(m["user_id"] == USER_A for m in items)


# ── update ──────────────────────────────────────────────────────────────────────


class TestUpdateMeal:
    def test_owner_can_update(self, client_a):
        created = client_a.post(
            BASE, json={"title": "Original", "meal_type": "lunch"}
        ).json()
        resp = client_a.put(f"{BASE}/{created['id']}", json={"title": "Updated Title"})
        assert resp.status_code == 200
        assert resp.json()["title"] == "Updated Title"

    def test_non_owner_cannot_update(self, clients_ab):
        client_a, client_b = clients_ab
        created = client_a.post(
            BASE, json={"title": "A's Meal", "meal_type": "lunch"}
        ).json()
        resp = client_b.put(f"{BASE}/{created['id']}", json={"title": "Hijacked"})
        assert resp.status_code == 403

    def test_update_nonexistent_returns_404(self, client_a):
        resp = client_a.put(f"{BASE}/99999", json={"title": "Ghost"})
        assert resp.status_code == 404

    def test_update_with_empty_body_returns_400(self, client_a):
        created = client_a.post(
            BASE, json={"title": "Meal", "meal_type": "lunch"}
        ).json()
        resp = client_a.put(f"{BASE}/{created['id']}", json={})
        assert resp.status_code == 400


# ── delete ──────────────────────────────────────────────────────────────────────


class TestDeleteMeal:
    def test_owner_can_delete(self, client_a):
        created = client_a.post(
            BASE, json={"title": "Doomed", "meal_type": "lunch"}
        ).json()
        resp = client_a.delete(f"{BASE}/{created['id']}")
        assert resp.status_code == 200
        assert client_a.get(f"{BASE}/{created['id']}").status_code == 404

    def test_non_owner_cannot_delete(self, clients_ab):
        client_a, client_b = clients_ab
        created = client_a.post(
            BASE, json={"title": "A's Meal", "meal_type": "dinner"}
        ).json()
        resp = client_b.delete(f"{BASE}/{created['id']}")
        assert resp.status_code == 403

    def test_delete_nonexistent_returns_404(self, client_a):
        resp = client_a.delete(f"{BASE}/99999")
        assert resp.status_code == 404


# ── pagination & filtering ──────────────────────────────────────────────────────


class TestMealsPaginationAndFiltering:
    def _seed(self, client, n_lunch: int = 3, n_dinner: int = 2) -> None:
        for i in range(n_lunch):
            client.post(BASE, json={"title": f"Lunch {i}", "meal_type": "lunch"})
        for i in range(n_dinner):
            client.post(BASE, json={"title": f"Dinner {i}", "meal_type": "dinner"})

    def _extract_items(self, body):
        if isinstance(body, dict):
            return body.get("data", [])
        return body

    def test_pagination_page_size_respected(self, client_a):
        self._seed(client_a, n_lunch=5, n_dinner=5)
        resp = client_a.get(f"{BASE}?page=1&page_size=3")
        assert resp.status_code == 200
        items = self._extract_items(resp.json())
        assert isinstance(items, list)
        assert len(items) <= 3

    def test_filter_by_lunch(self, client_a):
        self._seed(client_a)
        resp = client_a.get(f"{BASE}?meal_type=lunch")
        assert resp.status_code == 200
        items = self._extract_items(resp.json())
        assert all(m["meal_type"] == "lunch" for m in items)

    def test_filter_by_dinner(self, client_a):
        self._seed(client_a)
        resp = client_a.get(f"{BASE}?meal_type=dinner")
        assert resp.status_code == 200
        items = self._extract_items(resp.json())
        assert all(m["meal_type"] == "dinner" for m in items)

    def test_search_returns_matching_title(self, client_a):
        client_a.post(
            BASE, json={"title": "Spaghetti Bolognese", "meal_type": "dinner"}
        )
        client_a.post(BASE, json={"title": "Caesar Salad", "meal_type": "lunch"})
        resp = client_a.get(f"{BASE}?search=spaghetti")
        assert resp.status_code == 200
        items = self._extract_items(resp.json())
        assert any("Spaghetti" in m["title"] for m in items)
