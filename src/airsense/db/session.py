"""Database engine and transaction management."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from airsense.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the PostgreSQL connection engine."""
    settings = get_settings()

    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=1800,
        connect_args={
            "connect_timeout": 10,
            "options": "-c timezone=UTC",
        },
    )


@contextmanager
def session_scope() -> Iterator[Session]:
    """Provide a transactional database session."""
    with Session(
        bind=get_engine(),
        expire_on_commit=False,
    ) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
