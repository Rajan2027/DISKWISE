from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from backend.app import models  # noqa: F401  (register tables)
from backend.app.config import Settings
from backend.app.database import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
url = config.get_main_option("sqlalchemy.url") or Settings().database_url
target_metadata = Base.metadata


def run_migrations_online():
    engine = create_engine(url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=url.startswith("sqlite"))
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
