"""Settings come from environment variables; no secrets in source."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DISKWISE_DATABASE_URL", "sqlite:///./diskwise.db"))
    storage_dir: Path = field(default_factory=lambda: Path(os.getenv("DISKWISE_STORAGE_DIR", "./storage")).resolve())
    max_upload_bytes: int = field(default_factory=lambda: int(os.getenv("DISKWISE_MAX_UPLOAD_MB", "200")) * 1024 * 1024)
    max_files_per_request: int = field(default_factory=lambda: int(os.getenv("DISKWISE_MAX_FILES", "200")))
    auto_create_tables: bool = field(default_factory=lambda: os.getenv("DISKWISE_AUTO_CREATE_TABLES", "true").lower() == "true")
    recover_jobs: bool = field(default_factory=lambda: os.getenv("DISKWISE_RECOVER_JOBS", "true").lower() == "true")
    auth_secret_key: str = field(default_factory=lambda: os.getenv("DISKWISE_AUTH_SECRET_KEY", ""))
    auth_cookie_secure: bool = field(default_factory=lambda: os.getenv("DISKWISE_COOKIE_SECURE", "false").lower() == "true")
    auth_access_minutes: int = field(default_factory=lambda: int(os.getenv("DISKWISE_AUTH_ACCESS_MINUTES", "15")))
    auth_refresh_days: int = field(default_factory=lambda: int(os.getenv("DISKWISE_AUTH_REFRESH_DAYS", "30")))
    auth_session_max_days: int = field(default_factory=lambda: int(os.getenv("DISKWISE_AUTH_SESSION_MAX_DAYS", "90")))
    trust_proxy: bool = field(default_factory=lambda: os.getenv("DISKWISE_TRUST_PROXY", "false").lower() == "true")
    max_concurrent_jobs: int = field(default_factory=lambda: int(os.getenv("DISKWISE_MAX_CONCURRENT_JOBS", "2")))
    frontend_dist: str = field(default_factory=lambda: os.getenv("DISKWISE_FRONTEND_DIST", ""))   # built React app, served by the API (desktop app)
    cors_origins: tuple = field(default_factory=lambda: tuple(
        o for o in os.getenv("DISKWISE_CORS_ORIGINS", "http://localhost:5173").split(",") if o))
