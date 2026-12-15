from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..deps import get_db, get_storage
from ..models import AuditEvent, Dataset, FeatureExtraction, Job, PreprocessingRun
from ..schemas import JobOut, Page, PreprocessRequest
from datetime import datetime, timezone

from ..workers.jobs import CANCELLABLE_WHEN_RUNNING, run_preprocessing

router = APIRouter(tags=["jobs"], dependencies=[Depends(get_current_user)])


@router.post("/api/preprocessing/run", response_model=JobOut, status_code=202)
def start_preprocessing(body: PreprocessRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                        storage=Depends(get_storage)):
    if not db.scalar(select(Dataset).where(Dataset.id == body.dataset_id, Dataset.owner_id == db.info.get("owner_id"))):
        raise HTTPException(404, "Dataset not found")
    job = Job(kind="preprocessing", dataset_id=body.dataset_id,
              params=body.model_dump(exclude={"dataset_id"}), owner_id=db.info.get("owner_id"))
    db.add(job)
    db.commit()
    bg.add_task(run_preprocessing, request.app.state.session_factory, storage, job.id)
    return job


@router.get("/api/preprocessing/{job_id}", response_model=JobOut)
def preprocessing_status(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
    if not job or job.kind != "preprocessing":
        raise HTTPException(404, "Preprocessing job not found")
    return job


@router.get("/api/jobs", response_model=Page)
def list_jobs(status: str | None = None, kind: str | None = None, dataset_id: int | None = None,
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Job).where(Job.owner_id == db.info.get("owner_id"))
    for col, val in ((Job.status, status), (Job.kind, kind), (Job.dataset_id, dataset_id)):
        if val is not None:
            stmt = stmt.where(col == val)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Job.id.desc()).limit(limit).offset(offset))
    return Page(items=[JobOut.model_validate(j).model_dump(mode="json") for j in rows], total=total, limit=limit, offset=offset)


@router.get("/api/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.delete("/api/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Deletes the job and its derived outputs only. Datasets and raw FITS are never touched."""
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status in ("queued", "running", "cancelling"):
        raise HTTPException(409, "Active jobs cannot be deleted")
    keys = [r.storage_key for r in db.scalars(select(PreprocessingRun).where(PreprocessingRun.job_id == job.id, PreprocessingRun.owner_id == db.info.get("owner_id")))]
    feature_keys = [r.storage_key for r in db.scalars(select(FeatureExtraction).where(FeatureExtraction.job_id == job.id, FeatureExtraction.owner_id == db.info.get("owner_id")))]
    artifact_key = (job.result or {}).get("pipeline_artifact_key")
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="analysis.job_deleted",
                       detail={"job_id": job.id, "kind": job.kind}))
    db.delete(job)
    db.commit()
    for k in keys + feature_keys:
        storage.remove("processed", k, ".npz")
    if artifact_key:
        storage.remove("models", artifact_key, ".pkl")


def apply_cancel(db: Session, job: Job) -> Job:
    """Cancel a job: immediately while queued, cooperatively while running (if the job kind supports it)."""
    if job.status == "queued":
        job.status, job.finished_at = "cancelled", datetime.now(timezone.utc)
    elif job.status == "running":
        if job.kind not in CANCELLABLE_WHEN_RUNNING:
            raise HTTPException(409, f"A running {job.kind.replace('_', ' ')} job cannot be interrupted; it can be deleted once it finishes")
        job.status = "cancelling"            # honoured at the next checkpoint (image / epoch / experiment)
    elif job.status == "cancelling":
        raise HTTPException(409, "Cancellation is already in progress")
    else:
        raise HTTPException(409, f"Cannot cancel a {job.status} job")
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="analysis.job_cancel_requested",
                      detail={"job_id": job.id, "kind": job.kind}))
    db.commit()
    return job


@router.post("/api/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
    if not job:
        raise HTTPException(404, "Job not found")
    return apply_cancel(db, job)


RERUN = {"preprocessing": "run_preprocessing", "training": "run_training", "feature_extraction": "run_feature_extraction",
         "clustering": "run_clustering_job", "validation": "run_validation", "sensitivity": "run_sensitivity",
         "heldout": "run_heldout_evaluation"}


@router.post("/api/jobs/{job_id}/rerun", response_model=JobOut, status_code=202)
def rerun_job(job_id: int, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Creates a NEW job with identical parameters. The original job and its results are untouched."""
    from ..workers import jobs as W
    old = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
    if not old:
        raise HTTPException(404, "Job not found")
    if old.kind not in RERUN:
        raise HTTPException(422, f"Jobs of kind '{old.kind}' cannot be re-run")
    if old.status in ("queued", "running", "cancelling"):
        raise HTTPException(409, "Job is still active")
    new = Job(kind=old.kind, dataset_id=old.dataset_id, params=dict(old.params), owner_id=db.info.get("owner_id"))
    db.add(new)
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="analysis.job_rerun",
                       detail={"source_job_id": old.id, "new_job_id": new.id, "kind": old.kind}))
    db.commit()
    bg.add_task(getattr(W, RERUN[old.kind]), request.app.state.session_factory, storage, new.id)
    return new
