"""Database engine and migrations."""

from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

MIGRATIONS = Path(__file__).parent / "migrations"


def connect_args(schema: str = "") -> dict[str, Any]:
    """asyncpg arguments that put the tables in `schema` (empty: the login's default, public)."""
    return {"server_settings": {"search_path": schema}} if schema else {}


def make_engine(database_url: str, schema: str = "") -> AsyncEngine:
    return create_async_engine(
        database_url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args=connect_args(schema)
    )


def make_sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


def alembic_config(database_url: str, schema: str = "") -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    config.attributes["schema"] = schema
    return config


def upgrade(database_url: str, schema: str = "") -> None:
    """Create or update the tables, and the schema if one is named.

    Blocking; call it from a thread when inside an event loop.
    """
    command.upgrade(alembic_config(database_url, schema), "head")
