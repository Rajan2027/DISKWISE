import os, subprocess, sys, pathlib

from sqlalchemy import create_engine, inspect

from backend.app.config import Settings
from backend.app.database import Base
from backend.app import models  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_health_reports_database(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["database"] == "ok"


def test_migrations_match_models(tmp_path):
    db = tmp_path / "m.db"
    # Start from the real environment minus any DISKWISE_* settings so the run is isolated but portable:
    # on Windows a stripped environment (no SYSTEMROOT) breaks asyncio/Winsock inside the subprocess.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("DISKWISE_")}
    env["DISKWISE_DATABASE_URL"] = f"sqlite:///{db}"
    out = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    insp = inspect(create_engine(f"sqlite:///{db}"))
    assert set(insp.get_table_names()) - {"alembic_version"} == set(Base.metadata.tables)
    for t, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(t)} == {c.name for c in table.columns}, t
    down = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr


def test_auto_create_can_be_disabled(tmp_path):
    from backend.app.main import create_app
    s = Settings(database_url=f"sqlite:///{tmp_path/'x.db'}", storage_dir=tmp_path / "s", auto_create_tables=False, auth_secret_key="test-secret-key-at-least-32-characters-long")
    create_app(s)
    assert inspect(create_engine(s.database_url)).get_table_names() == []
