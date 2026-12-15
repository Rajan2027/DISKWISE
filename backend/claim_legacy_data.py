"""Explicitly transfer pre-authentication DiskWise rows to an administrator account."""
from __future__ import annotations

import sys

from sqlalchemy import update

from .app.config import Settings
from .app.database import make_engine, make_session_factory
from .app.models import (AuditEvent, Cluster, ClusterAssignment, ClusteringRun, Dataset, FeatureExtraction,
                         Image, Job, ModelVersion, PreprocessingRun, User, ValidationRun)

OWNED_MODELS = (Dataset, Image, Job, PreprocessingRun, ModelVersion, FeatureExtraction, ClusteringRun,
                Cluster, ClusterAssignment, ValidationRun)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m backend.claim_legacy_data ADMIN_EMAIL")
    email = sys.argv[1].strip().lower()
    settings = Settings()
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    with sessions.begin() as db:
        admin = db.query(User).filter(User.email == email, User.role == "admin", User.is_active.is_(True)).one_or_none()
        if not admin:
            raise SystemExit("An active administrator with that email was not found.")
        counts = {}
        for model in OWNED_MODELS:
            result = db.execute(update(model).where(model.owner_id.is_(None)).values(owner_id=admin.id))
            counts[model.__tablename__] = result.rowcount or 0
        total = sum(counts.values())
        if total:
            db.add(AuditEvent(user_id=admin.id, action="admin.legacy_data_claimed", detail=counts))
    print(f"Claimed {total} legacy rows for administrator {email}.")
    print(counts)


if __name__ == "__main__":
    confirmation = input("This assigns every unowned legacy research record to this administrator. Type CLAIM to continue: ")
    if confirmation != "CLAIM":
        raise SystemExit("Cancelled; no records were changed.")
    main()
