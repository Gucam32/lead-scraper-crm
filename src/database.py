from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool
from contextlib import contextmanager
from typing import Generator
import os

from src.config import settings

# Engine configuration
if settings.database_url.startswith("sqlite"):
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
else:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        echo=False,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db() -> None:
    """Initialize database - create all tables."""
    # Import all models to register them
    from src.models import (  # noqa: F401
        Lead, Business, DecisionMaker, CallLog, Campaign, List, Tag, DNCList
    )
    Base.metadata.create_all(bind=engine)


def drop_db() -> None:
    """Drop all tables - use with caution!"""
    Base.metadata.drop_all(bind=engine)


@contextmanager
def get_db() -> Generator:
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_session():
    """Dependency for FastAPI."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_direct():
    """Get database session directly (for CLI commands)."""
    return SessionLocal()