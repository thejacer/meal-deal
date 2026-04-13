"""
Database connection module.
"""

from sqlalchemy.orm import declarative_base, sessionmaker
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import get_settings

settings = get_settings()


engine = create_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


Base = declarative_base()


def create_db_and_tables():
    """Create database tables."""
    SQLModel.metadata.create_all(engine)


def get_session():
    """Get database session (generator for FastAPI dependencies)."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


from contextlib import contextmanager  # noqa: E402


@contextmanager
def get_session_context_manager():
    """Get database session as a context manager.

    Usage:
        async with get_session_context_manager() as session:
            # use session
            pass
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
