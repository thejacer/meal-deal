"""
Root conftest.py

Sets required environment variables before any app module is imported
so pydantic-settings can build Settings without a real .env file.

Uses Docker PostgreSQL for tests — matches production database engine.
Each test function gets a clean DB via table truncation.
"""

import os

os.environ.setdefault("MCP_SERVER_URL", "http://192.168.1.198:3000/sse")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("REFRESH_TOKEN_EXPIRE_DAYS", "7")
os.environ.setdefault("DEBUG", "false")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel, Session, text

# Import all app models so their tables get registered in metadata.
# This is required for pytest collection to discover fixtures properly.
import app.models.user  # noqa: F401
import app.models.token  # noqa: F401
import app.models.meal  # noqa: F401
import app.models.favorite  # noqa: F401
import app.models.share  # noqa: F401
import app.models.ai_provider  # noqa: F401
import app.models.plan_modifier  # noqa: F401
import app.models.week_plan  # noqa: F401

from app.core.config import get_settings

settings = get_settings()

TEST_DB_URL = settings.database_url


def _truncate_tables():
    """Delete all rows from known tables using per-table transactions.

    Each table is handled in its own transaction to avoid FK cascade failures.
    User table only removes test-created users (not static IDs 1 and 2).
    """
    from sqlalchemy import create_engine as _create_engine

    # Users with these IDs are part of the static test infrastructure
    protected_user_ids = {1, 2}

    engine = _create_engine(TEST_DB_URL, echo=False)
    with engine.connect() as conn:
        for table in _TABLES:
            try:
                conn.execute(text(f'DELETE FROM "{table}"'))
                conn.commit()  # commit each table individually to avoid FK cascade failures
            except Exception:
                pass  # Table may not exist yet — that's fine
        # Clean up test-created users but preserve seed users (IDs 1,2)
        try:
            if protected_user_ids:
                placeholders = ",".join(f"{i}" for i in protected_user_ids)
                conn.execute(
                    text(f'DELETE FROM "user" WHERE id NOT IN ({placeholders})')
                )
                conn.commit()
        except Exception:
            pass  # Table may not exist yet — that's fine
    engine.dispose()


# Build the test engine once at import time so models are registered
_test_engine = create_engine(
    TEST_DB_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=5,
)


@pytest.fixture(scope="session", autouse=True)
def _patch_app_db():
    """Replace the app's DB engine with PostgreSQL for the whole test session.

    Also seeds Users(id=1,2) into the database once at session start — these are
    needed by every test module that uses the auth-bypass pattern (``_ToggleableAuth``).
    Seed users are never truncated because they form the static test infrastructure.
    """
    import app.core.db as db_module

    SQLModel.metadata.create_all(_test_engine)

    # Seed static test users once per session (not per module, not per test).
    s_user = Session(_test_engine)
    if not s_user.get(__import__("app.models.user", fromlist=["User"]).User, 1):
        s_user.add(
            __import__("app.models.user", fromlist=["User"]).User(
                id=1, email="usera@test.com", hashed_password="testhash", is_active=True
            )
        )
        s_user.add(
            __import__("app.models.user", fromlist=["User"]).User(
                id=2, email="userb@test.com", hashed_password="testhash", is_active=True
            )
        )
        s_user.commit()
    s_user.close()

    original_engine = db_module.engine
    original_session_local = db_module.SessionLocal

    db_module.engine = _test_engine
    db_module.SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=_test_engine,
        class_=Session,
    )

    yield

    db_module.engine = original_engine
    db_module.SessionLocal = original_session_local


# Tables to truncate — child tables BEFORE parents (each in its own transaction).
# NOTE: "user" is intentionally excluded since seeded test users form static
# infrastructure needed across all test modules.
_TABLES = [
    "week_plan_meal",  # week_plan_id FK → week_plan; meal_id FK → meal
    "meal_reroll",  # original_meal_id → meal
    "ai_task",  # various FKs
    "share",  # user_id, meal_ids
    "favorite",  # user_id, meal_id
    "plan_modifier",  # may reference entities
    "refresh_tokens",  # user_id → user
    "user_ai_config",  # user_id → user
    "meal",  # week_plan_id → week_plan (delete before week_plan)
    "week_plan",  # root of plan hierarchy
]


@pytest.fixture(autouse=True)
def _clean_db_between_tests(_patch_app_db):
    """Truncate all tables before each test so tests are isolated."""
    yield
    _truncate_tables()
