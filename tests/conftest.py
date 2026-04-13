"""
Shared pytest fixtures for meal-deal-app tests.
"""

import pytest
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.core.db as db_module

# Use SQLite in-memory for testing
TEST_DATABASE_URL = "sqlite://"


@pytest.fixture(scope="module")
def test_engine():
    """Create a session-scoped in-memory SQLite engine with shared cache."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture(scope="module")
def seed_users(test_engine):
    """Seed test users (IDs 1 and 2) into the DB at module scope.

    These users persist for the lifetime of the module's test_engine and are
    NOT rolled back between tests, which is intentional — they represent the
    authenticated identities used throughout the test suite.
    """
    from app.models.user import User

    with Session(test_engine) as session:
        existing = session.get(User, 1)
        if not existing:
            session.add(User(id=1, email="usera@test.com", hashed_password="testhash", is_active=True))
            session.add(User(id=2, email="userb@test.com", hashed_password="testhash", is_active=True))
            session.commit()
    yield


@pytest.fixture(scope="module")
def _patch_app_db(test_engine):
    """Patch app.core.db.SessionLocal to use the test engine for the whole session."""
    TestSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
        class_=Session,
    )
    original = db_module.SessionLocal
    db_module.SessionLocal = TestSessionLocal
    yield TestSessionLocal
    db_module.SessionLocal = original


@pytest.fixture(scope="function")
def db_session(test_engine, seed_users):
    """Create a fresh database session for each test, with rollback isolation."""
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()
