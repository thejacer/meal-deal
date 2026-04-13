"""
Root conftest.py

Sets required environment variables before any app module is imported
so pydantic-settings can build Settings without a real .env file.

Patches the app's DB engine to use SQLite for tests so no Postgres is needed.
Each test function gets a clean DB via table truncation.
"""

import os

# Must be set BEFORE any app import
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("MCP_SERVER_URL", "http://localhost:3000/sse")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("REFRESH_TOKEN_EXPIRE_DAYS", "7")
os.environ.setdefault("DEBUG", "false")

import pytest
from sqlalchemy import event
from sqlmodel import SQLModel, create_engine, Session, text
from sqlalchemy.orm import sessionmaker


TEST_DB_URL = "sqlite:///./test.db"

# Build the test engine once at import time so models are registered
_test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


@event.listens_for(_test_engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _connection_record):
    """Disable FK enforcement in SQLite so tests don't need real FK rows."""
    dbapi_conn.execute("PRAGMA foreign_keys=OFF")


@pytest.fixture(scope="session", autouse=True)
def _patch_app_db():
    """Replace the app's DB engine with SQLite for the whole test session."""
    import app.core.db as db_module

    SQLModel.metadata.create_all(_test_engine)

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
    SQLModel.metadata.drop_all(_test_engine)
    _test_engine.dispose()


# Tables to truncate in reverse FK dependency order
_TABLES = [
    "refresh_tokens",
    "share",
    "favorite",
    "meal",
    "user",
]


@pytest.fixture(autouse=True)
def _clean_db_between_tests(_patch_app_db):
    """Truncate all tables before each test so tests are isolated."""
    yield
    with _test_engine.connect() as conn:
        for table in _TABLES:
            try:
                conn.execute(text(f'DELETE FROM "{table}"'))
            except Exception:
                pass  # Table may not exist yet — that's fine
        conn.commit()
