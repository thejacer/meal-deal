# Meal Deal Application - AGENTS.md

## Quick Commands

### Docker (Recommended)
```bash
docker compose up --build       # Dev with hot-reload
docker compose --profile prod up  # Production build
docker compose down -v          # Stop + remove volumes
```

### Local Development
**Backend:**
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend:**
```bash
cd frontend && npm run dev      # Vite on port 3010
npm run build                   # TypeScript + Vite production build
npm run lint                    # ESLint (--max-warnings 0)
```

### Linting & Tests (Backend)
```bash
ruff check . --fix              # Auto-fix lint issues
ruff format .                   # Format (double quotes, 88 chars)
mypy .                          # Strict type checking
pytest tests/ -v                # All tests (SQLite SQLite file-based)
pytest tests/test_auth_api.py::test_login_success -v  # Single test
pytest tests/ --cov=app --cov-report=html    # Coverage
```

## Architecture & Gotchas

### Key Files
- `app/main.py` — FastAPI app entry; starts APScheduler background job
- `app/api/main.py` — Router aggregator (auth, meals, favorites, modifiers, sharing, ai_meal_planner)
- `app/core/db.py` — **Synchronous** SQLModel engine (never import at module level in services)
- `app/core/config.py` — Settings; note access token defaults to 24h, refresh to 30 days
- `root conftest.py` — Sets env vars before any app import, patches DB for tests

### Request Flow
```
app/main.py → app/api/main.py → app/api/routes/<feature>.py
→ app/services/<feature>_service.py → app/core/db.py
```

### Database
- **Sync-only** engine despite `async_database_url` field existing (unused)
- Postgres port mapping: 5433 (local) → 5432 (internal Docker)
- Tests use SQLite (`root conftest.py` patches `app.core.db.engine`)
- Models in `app/models/`; each exports `Base`, `Create`, `Update` SQLModel variants

### Authentication
JWT-based (`app/core/security.py`). Dependencies in `app/api/deps.py`:
- `get_current_user` — required auth (401 if missing)
- `get_optional_current_user` — returns None if not authenticated
- `get_token_from_request` — sync version for non-async contexts

Refresh token rotation with blacklist in `app/crud/token_blacklist.py`.

### AI Meal Planning
Two-step workflow:
1. **draft** — AI generates meal titles; user approves
2. **approved** — triggers recipe generation (`processing` → `complete`)

Background scheduler in `app/core/scheduler.py` (APScheduler) auto-generates weekly plans.

Providers abstracted under `app/core/ai/base.py`: OpenAI, Gemini, Anthropic, OpenRouter, llama.cpp.

### Testing Gotchas
- **No Postgres needed** — SQLite patches via `conftest.py`
- Tables truncated between each test (`root conftest.py` `_clean_db_between_tests`)
- `tests/conftest.py` provides `db_session`, `seed_users` (IDs 1,2 persist at module scope)
- `asyncio_mode = "auto"` — async tests work without extra decorator
- Tests exempt from mypy strict (`disallow_untyped_defs = false`)

## Environment Variables (Non-Obvious Defaults)

```bash
DATABASE_URL=postgresql://meal_user:meal_password@localhost:5433/meal_deal_db  # Local dev
MCP_SERVER_URL=http://localhost:3000/sse                                      # Required for AI
SECRET_KEY=<generate with openssl rand -hex 32>
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440          # Defaults to 24 hours (not 30!)
REFRESH_TOKEN_EXPIRE_DAYS=30              # Defaults to 30 days (not 7!)
```

AI keys (`OPENAI_API_KEY`, `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`) are optional; required only when using AI meal planning.

## Port Map
- Backend: 8000
- Frontend dev: 3010
- PostgreSQL: 5433 (local), 5432 (Docker internal)
- MCP server: 3000
- Prod frontend (Docker): 80

## Language Versions
- **Python**: 3.12 (Docker), 3.11 (pyproject.toml target)
- **Node**: 20 (frontend Docker image)
- **TypeScript**: strict mode, noUnusedLocals/Parameters enabled

## Docker Notes
- External network dependency: `mcp_network` (named `new_couchdb_mcp_default`) must exist for MCP integration
- Backend health check at `/backend:8000/`; frontend at `/` on port 3010/80

## Session Summary: Week Plan Fixes & State Bug

### Fixed - 10 failing backend tests (33 passed, 0 failures)
All week plan workflow tests pass against Docker PostgreSQL. Backend fixes include:

| Test File | Test | Fix |
|-----------|------|-----|
| `test_week_plan_workflow.py` | `test_get_plan_by_id_requires_auth` | Changed `/week-plan/{id}` from `get_optional_current_user` → `get_current_user`; added `{"week_plan": ..., "meals": ...}` response wrapper |
| Same | `test_returns_plan_with_meals`, `test_switch_plan_via_week_plan_id` | Response wrapper fix (above) |
| Same | `test_returns_most_recent_with_saved_meals` | `/current` route now wraps response as `{week_plan: {...}, meals: [...]}` |
| Same | `test_get_shared_plan_returns_data` | Shared endpoint response wrapper added |
| Same | `test_cannot_approve_completed_meal`, `test_cannot_approve_rejected_meal` | `queue_meal_approval()` now raises ValueError for completed/rejected meals instead of silent success |
| Same | `test_cannot_delete_shared_meal`, `test_move_meal_other_user` | Changed service from `ValueError("Access denied...")` → `PermissionError(...)`; route handler catches it as 403 |
| Same | `test_delete_meal_removes_from_list` | Test was missing `_seed_week_plan_meal()` call and actual DELETE request |
| Same | `test_returns_plans_for_month`, `test_future_week_plan_shows_in_month` | Removed `exists_subquery` filter from `list_week_plans_for_month()`; changed `created_at` → `week_start` for date filtering |

### Fixed - Frontend state bug (user couldn't make new plan after approving)
When navigating to a week that has no existing plan, `completedMeals` wasn't cleared, so the app showed "Unapprove all meals" with wrong meal data.

| File | Lines | Fix |
|------|-------|-----|
| `frontend/src/pages/AIMealPlanner.tsx` | 239-261 (mount effect) | Added `setCompletedMeals({})` when no plan found for incoming week |
| Same | 478-501 (pending task effect) | Check that returned plan's `week_start` matches displayed week before loading; added fallback clear state |
| Same | 297-316 | Added `else` branch to clear state when neither API nor cache returns data |
| Same | Type definition | Added `week_start` to `getCurrentWeekPlan()` return type in `aiPlanner.ts:244` |

### Resolved - Conflicting test expectations
`test_idempotent_approve_completes_successfully` was renamed to `test_idempotent_approve_completes_after_first`. Meal status changed from `"completed"` → `"draft"`, test now validates: first approval returns 200, second immediate call is idempotent (200). Third call removed since approving an already-completed meal correctly returns 400 (matches `test_cannot_approve_completed_meal`).

Current status: **157 passed, 0 failed, 1 skipped** against Docker PostgreSQL.
