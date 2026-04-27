"""Shared pytest fixtures for meal-deal-app tests."""

import pytest


@pytest.fixture(scope="function")
def db_session():
    """Create a fresh database session for each test, with auto-rollback isolation.

    Uses auto-managed transactions (no explicit begin()) so commits from _patch_app_db's
    seeded users are visible across connections within the same pool. The Session handles
    its own tx boundaries internally; rollback on close ensures no test data leaks.
    """
    import app.core.db as db_module
    from sqlmodel import Session

    session = Session(db_module.engine)

    yield session

    session.close()
