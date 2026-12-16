from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from backend.app import models  # noqa: F401
from backend.app.config import Settings
from backend.app.database import Base, normalize_database_url


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# Resolve and normalize the database URL.
raw_url = (
    config.get_main_option("sqlalchemy.url")
    or Settings().database_url
)

url = normalize_database_url(raw_url)

# SQLAlchemy metadata used by Alembic.
target_metadata = Base.metadata


def run_migrations_online() -> None:
    """Run database migrations using an online connection."""

    connect_args = {}

    if url.startswith("postgresql"):
        connect_args = {
            "connect_timeout": 20,
        }

    elif url.startswith("sqlite"):
        connect_args = {
            "check_same_thread": False,
        }

    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=url.startswith("sqlite"),
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        engine.dispose()


run_migrations_online()