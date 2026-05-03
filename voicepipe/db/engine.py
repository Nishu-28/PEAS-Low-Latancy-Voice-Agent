"""Database engine and session management."""
from __future__ import annotations

import os
import ssl
from contextlib import asynccontextmanager
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from voicepipe.db.models import Base

# Default to SQLite for development, PostgreSQL for production
DEFAULT_DB_URL = "sqlite+aiosqlite:///voicepipe.db"


def _prepare_url(raw_url: str) -> tuple[str, dict]:
    """Convert a raw database URL to asyncpg-compatible format + engine kwargs."""
    db_url = raw_url

    # Convert postgres:// or postgresql:// to postgresql+asyncpg://
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif db_url.startswith("postgresql://") and "+asyncpg" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    kwargs: dict = {}

    if "postgresql" in db_url:
        # Parse and clean URL params that asyncpg doesn't understand
        parsed = urlparse(db_url)
        params = parse_qs(parsed.query)

        # Remove channel_binding (not supported by asyncpg)
        params.pop("channel_binding", None)

        # Handle sslmode
        sslmode = params.pop("sslmode", ["prefer"])[0]

        # Rebuild query string
        clean_params = {k: v[0] for k, v in params.items()}
        new_query = urlencode(clean_params) if clean_params else ""
        db_url = urlunparse(parsed._replace(query=new_query))

        # Configure SSL for Neon / cloud PostgreSQL
        connect_args: dict = {"timeout": 30}
        if sslmode == "require":
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
            connect_args["ssl"] = ssl_ctx
        kwargs["connect_args"] = connect_args

        kwargs["pool_size"] = int(os.environ.get("DB_POOL_SIZE", "5"))
        kwargs["max_overflow"] = int(os.environ.get("DB_MAX_OVERFLOW", "20"))
        kwargs["pool_pre_ping"] = True

    return db_url, kwargs


_engine = None
_session_factory = None


def init_engine(url: str | None = None):
    global _engine, _session_factory
    raw = url or os.environ.get("DATABASE_URL", DEFAULT_DB_URL)
    db_url, kwargs = _prepare_url(raw)
    _engine = create_async_engine(db_url, echo=False, **kwargs)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


async def create_tables():
    """Create all tables. Call once at startup."""
    engine = _engine or init_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_tables():
    """Drop all tables. Use only in tests."""
    engine = _engine or init_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        init_engine()
    return _session_factory


@asynccontextmanager
async def get_db():
    """Async context manager for a database session."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
