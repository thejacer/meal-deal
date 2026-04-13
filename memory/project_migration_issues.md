---
name: Migration gotcha - host port vs container port
description: Migrations must be run with port 5433 (host-mapped) not 5432; .env fixed to reflect this
type: project
---

Migration scripts must be run from the host with `DATABASE_URL=postgresql://meal_user:meal_password@localhost:5433/meal_deal_db`. The `.env` file has been updated to use port 5433.

**Why:** The meal_deal_postgres container exposes PostgreSQL on host port 5433 (not 5432). Port 5432 on localhost maps to a different PostgreSQL instance (scopecontrol_dev-postgres-1). Running migrations without the correct port silently migrates the wrong DB.

**How to apply:** Always run migrations like: `python3 app/migrations/004_week_plan_share.py`. The updated .env ensures `get_settings()` picks up the right URL.
