"""
Isolated Async Database Engine & Session Manager for the Bangladesh Tourism Image Intelligence System.

Completely separate from the production hotel/booking database engine (`app.core.database`)
so research discovery, license checks, and image approvals never modify production hotel inventory.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

from app.core.config import settings

logger = logging.getLogger(__name__)


class ResearchBase(AsyncAttrs, DeclarativeBase):
    """Isolated declarative base for the tourism image research database."""
    pass


def _ensure_sqlite_parent(db_url: str) -> None:
    if db_url.startswith("sqlite") and ":memory:" not in db_url:
        # Handle sqlite+aiosqlite:///C:/... or sqlite+aiosqlite:////...
        raw_path = db_url.split("///", 1)[-1]
        if raw_path:
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def create_research_engine(db_url: str | None = None) -> AsyncEngine:
    url = db_url or settings.RESEARCH_IMAGE_DATABASE_URL
    _ensure_sqlite_parent(url)
    kwargs: dict = {"echo": settings.DB_ECHO, "future": True}
    if "sqlite" in url:
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs.update({
            "pool_size": 5,
            "max_overflow": 10,
            "pool_pre_ping": True,
        })
    return create_async_engine(url, **kwargs)


research_engine: AsyncEngine = create_research_engine()

ResearchSessionLocal = async_sessionmaker(
    bind=research_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def init_research_db(target_engine: AsyncEngine | None = None) -> None:
    """Create research database tables if they do not exist."""
    import app.models.tourism_image_research  # noqa: F401 — ensure models are registered

    eng = target_engine or research_engine
    async with eng.begin() as conn:
        await conn.run_sync(ResearchBase.metadata.create_all)


async def get_research_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async session bound strictly to the research database."""
    await init_research_db()
    async with ResearchSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def dispose_research_engine() -> None:
    await research_engine.dispose()
