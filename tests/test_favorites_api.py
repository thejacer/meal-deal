"""
Integration tests for the Favorites API endpoints.

Favorites routes use Depends(get_favorites_service) so we override the
dependency factory directly. The delete endpoint is at /{user_id}/{meal_id}.
"""

import pytest
from fastapi.testclient import TestClient

import app.api.routes.favorites as favorites_module
import app.api.routes.meals as meals_module
from app.api.deps import get_current_user, get_optional_current_user
from app.core.db import get_session
from app.main import app
from app.services.favorites_service import FavoritesService
from app.services.meals_service import MealsService


USER_A = 1
USER_B = 2


# ── helpers ─────────────────────────────────────────────────────────────────────


class _ToggleableAuth:
    """Callable dep whose user_id can be changed between requests."""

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


def _override_services(db_session):
    """Register service + session overrides on the FastAPI app."""
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[meals_module.get_meals_service] = lambda: MealsService(
        db_session
    )
    app.dependency_overrides[favorites_module.get_favorites_service] = lambda: (
        FavoritesService(db_session)
    )


# ── fixtures ─────────────────────────────────────────────────────────────────────


@pytest.fixture()
def client_a(db_session):
    """TestClient authenticated as USER_A."""
    auth_dep = _ToggleableAuth(USER_A)
    opt_dep = _ToggleableOptionalAuth(USER_A)

    _override_services(db_session)
    app.dependency_overrides[get_current_user] = auth_dep
    app.dependency_overrides[get_optional_current_user] = opt_dep

    with TestClient(app) as c:
        yield _UserProxy(c, USER_A, auth_dep, opt_dep)

    app.dependency_overrides = {}


@pytest.fixture()
def clients_ab(db_session):
    """Both users sharing a single TestClient and the same DB session."""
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


# ── helpers ─────────────────────────────────────────────────────────────────────


def _create_meal(
    client: _UserProxy, title: str = "Test Meal", meal_type: str = "lunch"
) -> int:
    resp = client.post("/meals", json={"title": title, "meal_type": meal_type})
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


# ── auth guards ─────────────────────────────────────────────────────────────────


class TestFavoritesAuthGuards:
    def test_list_requires_auth(self):
        app.dependency_overrides = {}
        with TestClient(app) as c:
            resp = c.get("/favorites/")
        assert resp.status_code == 401

    def test_add_requires_auth(self):
        app.dependency_overrides = {}
        with TestClient(app) as c:
            resp = c.post("/favorites/", json={"meal_id": 1})
        assert resp.status_code == 401


# ── list favorites ───────────────────────────────────────────────────────────────


class TestListFavorites:
    def test_empty_list_initially(self, client_a):
        resp = client_a.get("/favorites/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_own_favorites_only(self, clients_ab):
        client_a, client_b = clients_ab
        meal_id = _create_meal(client_a)
        client_a.post("/favorites/", json={"meal_id": meal_id})

        resp_b = client_b.get("/favorites/")
        assert resp_b.status_code == 200
        assert resp_b.json() == []

        resp_a = client_a.get("/favorites/")
        assert len(resp_a.json()) == 1


# ── add favorite ────────────────────────────────────────────────────────────────


class TestAddFavorite:
    def test_add_valid_meal(self, client_a):
        meal_id = _create_meal(client_a)
        resp = client_a.post("/favorites/", json={"meal_id": meal_id})
        assert resp.status_code == 201
        body = resp.json()
        assert body["meal_id"] == meal_id
        assert body["user_id"] == USER_A

    def test_add_duplicate_returns_400(self, client_a):
        meal_id = _create_meal(client_a)
        client_a.post("/favorites/", json={"meal_id": meal_id})
        resp = client_a.post("/favorites/", json={"meal_id": meal_id})
        assert resp.status_code == 400


# ── remove favorite ─────────────────────────────────────────────────────────────


class TestRemoveFavorite:
    def test_owner_can_remove(self, client_a):
        meal_id = _create_meal(client_a)
        client_a.post("/favorites/", json={"meal_id": meal_id})

        resp = client_a.delete(f"/favorites/{USER_A}/{meal_id}")
        assert resp.status_code == 204
        assert client_a.get("/favorites/").json() == []

    def test_remove_nonexistent_returns_404(self, client_a):
        resp = client_a.delete(f"/favorites/{USER_A}/99999")
        assert resp.status_code == 404

    def test_cannot_remove_other_users_favorite(self, clients_ab):
        client_a, client_b = clients_ab
        meal_id = _create_meal(client_a)
        client_a.post("/favorites/", json={"meal_id": meal_id})

        resp = client_b.delete(f"/favorites/{USER_A}/{meal_id}")
        assert resp.status_code == 403


# ── is_favorited ────────────────────────────────────────────────────────────────


class TestIsFavorited:
    def test_returns_false_when_not_favorited(self, client_a):
        meal_id = _create_meal(client_a)
        resp = client_a.get(f"/favorites/is_favorited/{USER_A}/{meal_id}")
        assert resp.status_code == 200
        assert resp.json()["is_favorited"] is False

    def test_returns_true_after_favoriting(self, client_a):
        meal_id = _create_meal(client_a)
        client_a.post("/favorites/", json={"meal_id": meal_id})
        resp = client_a.get(f"/favorites/is_favorited/{USER_A}/{meal_id}")
        assert resp.status_code == 200
        assert resp.json()["is_favorited"] is True

    def test_cannot_check_other_users_status(self, clients_ab):
        client_a, client_b = clients_ab
        meal_id = _create_meal(client_a)
        # User B checks USER_A's status — should be 403
        resp = client_b.get(f"/favorites/is_favorited/{USER_A}/{meal_id}")
        assert resp.status_code == 403
