"""Alembic migration environment."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from airsense.core.config import get_settings
from airsense.db import models  # noqa: F401
from airsense.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

MANAGED_SCHEMAS = {
    "reference",
    "bronze",
    "silver",
    "gold",
    "monitoring",
}


def include_name(name, type_, parent_names):
    """Restrict migration discovery to managed schemas."""
    if type_ == "schema":
        return name in MANAGED_SCHEMAS

    return True


def run_migrations_offline() -> None:
    """Generate migrations without a live connection."""
    context.configure(
        url=get_settings().database_url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Execute migrations against PostgreSQL."""
    engine = create_engine(
        get_settings().database_url,
        poolclass=pool.NullPool,
    )

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
