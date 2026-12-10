"""SQLAlchemy 2.0 database engine, session factory, and FastAPI dependency."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


def create_engine_for_url(database_url: str) -> Engine:
    """Create a SQLAlchemy engine supporting both PostgreSQL and SQLite."""
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )


_settings = get_settings()
engine: Engine = create_engine_for_url(_settings.DATABASE_URL)
SessionLocal: sessionmaker[Session] = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    """Yield a scoped SQLAlchemy session and close it after request completion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
