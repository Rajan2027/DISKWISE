from __future__ import annotations

import secrets
from pathlib import Path
from dataclasses import replace

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import datasets, images, insights, jobs, pipeline, settings as settings_api
from .auth import router as auth_router
from .config import Settings
from .database import Base, make_engine, make_session_factory
from .services.storage import Storage


def _recover_interrupted_jobs(session_factory) -> None:
    """Jobs are in-process; after a restart anything unfinished can never complete. Single-process deployments only."""
    from datetime import datetime, timezone
    from sqlalchemy import inspect, update
    from .models import Job
    with session_factory() as db:
        if "jobs" not in inspect(db.get_bind()).get_table_names():
            return
        db.execute(update(Job).where(Job.status.in_(["queued", "running", "cancelling"])).values(
            status="failed", error="Interrupted by a server restart.", finished_at=datetime.now(timezone.utc)))
        db.commit()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    if not settings.auth_secret_key:
        if not settings.auto_create_tables:
            raise ValueError("Set DISKWISE_AUTH_SECRET_KEY to a stable random value before production startup")
        settings = replace(settings, auth_secret_key=secrets.token_urlsafe(48))
    if len(settings.auth_secret_key) < 32 or "replace-with" in settings.auth_secret_key.lower():
        raise ValueError("DISKWISE_AUTH_SECRET_KEY must contain at least 32 characters and must not be the example placeholder")
    if settings.auth_access_minutes < 5 or settings.auth_access_minutes > 60:
        raise ValueError("DISKWISE_AUTH_ACCESS_MINUTES must be between 5 and 60")
    if settings.auth_refresh_days < 1 or settings.auth_refresh_days > 90:
        raise ValueError("DISKWISE_AUTH_REFRESH_DAYS must be between 1 and 90")
    from .workers import jobs as _jobs
    _jobs.configure_concurrency(max(1, settings.max_concurrent_jobs))
    app = FastAPI(title="DISKWISE API", version="0.1.0",
                  description="ALMA protoplanetary disk clustering platform. Structures are reported as "
                              "candidate morphological features, never as planet detections.")
    engine = make_engine(settings.database_url)
    if settings.auto_create_tables:          # dev convenience; production sets false and runs `alembic upgrade head`
        Base.metadata.create_all(engine)
    app.state.settings = settings
    app.state.auth_rate_buckets = {}
    import threading
    app.state.auth_rate_lock = threading.Lock()
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.storage = Storage(settings.storage_dir)
    if settings.auto_create_tables or settings.recover_jobs:
        _recover_interrupted_jobs(app.state.session_factory)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["Authorization", "Content-Type"], allow_credentials=True)

    @app.middleware("http")
    async def enforce_allowed_origin(request, call_next):
        # CORS alone does not prevent a browser from sending a credentialed state-changing request.
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin and origin not in settings.cors_origins:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "Untrusted request origin"}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
            h.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if settings.auth_cookie_secure:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    app.include_router(auth_router)
    for r in (datasets.router, images.router, jobs.router, pipeline.router, insights.router, settings_api.router):
        app.include_router(r)

    @app.get("/api/health", tags=["system"])
    def health():
        from sqlalchemy import text
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db = "ok"
        except Exception:
            db = "unavailable"
        from fastapi.responses import JSONResponse
        return JSONResponse({"status": "ok" if db == "ok" else "degraded", "database": db, "version": app.version},
                            status_code=200 if db == "ok" else 503)

    if settings.frontend_dist:
        from .spa import mount_frontend
        mount_frontend(app, Path(settings.frontend_dist))      # registered last so every /api route wins
    return app

