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
    """Get database session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
