
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import (
    DeclarativeBase,
    Session,
    sessionmaker,
    with_loader_criteria,
)
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to use the Psycopg 3 driver."""
    url = url.strip()

    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]

    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]

    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + url[len("postgresql+psycopg2://"):]

    return url


def make_engine(url: str):
    url = normalize_database_url(url)

    kwargs = {}

    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}

    if url.endswith(":memory:"):
        kwargs["poolclass"] = StaticPool

    engine = create_engine(url, **kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(engine):
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


@event.listens_for(Session, "do_orm_execute")
def _tenant_filter(execute_state):
    """Automatically scope API ORM reads to the authenticated user's owned rows."""
    owner_id = execute_state.session.info.get("owner_id")

    if (
        not owner_id
        or not execute_state.is_select
        or execute_state.is_relationship_load
    ):
        return

    from .models import (
        Cluster,
        ClusterAssignment,
        ClusteringRun,
        Dataset,
        FeatureExtraction,
        Image,
        Job,
        ModelVersion,
        PreprocessingRun,
        ValidationRun,
    )

    for model in (
        Dataset,
        Image,
        Job,
        PreprocessingRun,
        ModelVersion,
        FeatureExtraction,
        ClusteringRun,
        Cluster,
        ClusterAssignment,
        ValidationRun,
    ):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                model,
                lambda cls: cls.owner_id == owner_id,
                include_aliases=True,
            )
        )
