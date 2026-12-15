from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..deps import get_db, get_settings, get_storage
from ..models import AuditEvent, ClusteringRun, Dataset, FeatureExtraction, Image, Job, PreprocessingRun
from ..schemas import DatasetCreate, DatasetOut, ImageOut, Page, UploadResponse
from ..services.ingest import ingest_upload

router = APIRouter(prefix="/api/datasets", tags=["datasets"], dependencies=[Depends(get_current_user)])


def _out(db: Session, ds: Dataset) -> DatasetOut:
    n = db.scalar(select(func.count()).select_from(Image).where(Image.dataset_id == ds.id)) or 0
    return DatasetOut.model_validate({**{c: getattr(ds, c) for c in
                                         ("id", "name", "description", "source", "provenance", "created_at")}, "n_images": n})


def _get(db: Session, dataset_id: int) -> Dataset:
    ds = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.owner_id == db.info.get("owner_id")))
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return ds


@router.post("", response_model=DatasetOut, status_code=201)
def create_dataset(body: DatasetCreate, db: Session = Depends(get_db)):
    ds = Dataset(**body.model_dump(), owner_id=db.info.get("owner_id"))
    db.add(ds)
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="dataset.created", detail={"name": ds.name}))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A dataset with this name already exists")
    return _out(db, ds)


@router.get("", response_model=Page)
def list_datasets(q: str | None = None, source: str | None = None,
                  sort: str = Query("created_at", pattern="^(created_at|name)$"),
                  order: str = Query("desc", pattern="^(asc|desc)$"),
                  limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Dataset).where(Dataset.owner_id == db.info.get("owner_id"))
    if q:
        stmt = stmt.where(Dataset.name.ilike(f"%{q}%"))
    if source:
        stmt = stmt.where(Dataset.source == source)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = getattr(Dataset, sort)
    stmt = stmt.order_by(col.desc() if order == "desc" else col.asc()).limit(limit).offset(offset)
    return Page(items=[_out(db, d).model_dump(mode="json") for d in db.scalars(stmt)], total=total, limit=limit, offset=offset)


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(dataset_id: int, db: Session = Depends(get_db)):
    return _out(db, _get(db, dataset_id))


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    ds = _get(db, dataset_id)
    owner_id = db.info.get("owner_id")
    raw_keys = [i.storage_key for i in ds.images]
    pre_runs = list(db.scalars(select(PreprocessingRun).where(
        PreprocessingRun.dataset_id == ds.id, PreprocessingRun.owner_id == owner_id)))
    pre_ids = [r.id for r in pre_runs]
    proc_keys = [r.storage_key for r in pre_runs]
    feature_runs = list(db.scalars(select(FeatureExtraction).where(
        FeatureExtraction.preprocessing_run_id.in_(pre_ids), FeatureExtraction.owner_id == owner_id))) if pre_ids else []
    feature_ids = [r.id for r in feature_runs]
    proc_keys.extend(r.storage_key for r in feature_runs)
    cluster_runs = list(db.scalars(select(ClusteringRun).where(
        ClusteringRun.feature_extraction_id.in_(feature_ids), ClusteringRun.owner_id == owner_id))) if feature_ids else []
    # Every derived job (preprocessing, extraction, clustering, sensitivity, validation) is removed with the
    # dataset so no "completed" job is left pointing at results that no longer exist. Training jobs are kept:
    # trained models intentionally outlive the dataset and reference their training job.
    job_ids = {r.job_id for r in pre_runs} | {r.job_id for r in feature_runs} | {r.job_id for r in cluster_runs}
    related_jobs = {j.id: j for j in db.scalars(select(Job).where(Job.dataset_id == ds.id, Job.owner_id == owner_id))}
    if job_ids:
        related_jobs.update({j.id: j for j in db.scalars(select(Job).where(Job.id.in_(job_ids), Job.owner_id == owner_id))})
    if any(j.status in ("queued", "running", "cancelling") for j in related_jobs.values()):
        raise HTTPException(409, "This dataset has analysis jobs in progress; wait for them to finish or cancel them first")
    artifact_keys = [(j.result or {}).get("pipeline_artifact_key") for j in related_jobs.values() if j.kind == "clustering"]
    # Remove database records first. The filesystem keys were captured before
    # cascades so derived arrays and clustering artifacts do not become orphans.
    db.add(AuditEvent(user_id=owner_id, action="dataset.deleted", detail={"dataset_id": ds.id, "name": ds.name,
                                                                            "raw_files": len(raw_keys), "derived_arrays": len(proc_keys)}))
    db.delete(ds)
    for j in related_jobs.values():
        if j.kind != "training":
            db.delete(j)
    db.commit()
    for k in raw_keys:
        storage.remove("raw", k, ".fits")
    for k in proc_keys:
        storage.remove("processed", k, ".npz")
    for k in artifact_keys:
        if k:
            storage.remove("models", k, ".pkl")


@router.post("/{dataset_id}/upload", response_model=UploadResponse)
async def upload(dataset_id: int, files: list[UploadFile] = File(...), layer: int = Query(0, ge=0, le=16),
                 db: Session = Depends(get_db), storage=Depends(get_storage), settings=Depends(get_settings)):
    _get(db, dataset_id)
    if len(files) > settings.max_files_per_request:
        raise HTTPException(413, f"At most {settings.max_files_per_request} files per request")
    results = [await ingest_upload(db, storage, dataset_id, f, settings.max_upload_bytes, layer) for f in files]
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="dataset.upload_completed",
                       detail={"dataset_id": dataset_id, "files": len(results),
                               "stored": sum(r.status == "stored" for r in results),
                               "duplicates": sum(r.status == "duplicate" for r in results),
                               "rejected": sum(r.status == "rejected" for r in results)}))
    db.commit()
    return UploadResponse(dataset_id=dataset_id, results=results)


@router.get("/{dataset_id}/images", response_model=Page)
def list_images(dataset_id: int, q: str | None = None, sort: str = Query("original_filename", pattern="^(original_filename|uploaded_at|id)$"),
                order: str = Query("asc", pattern="^(asc|desc)$"), limit: int = Query(50, ge=1, le=500),
                offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    _get(db, dataset_id)
    stmt = select(Image).where(Image.dataset_id == dataset_id, Image.owner_id == db.info.get("owner_id"))
    if q:
        stmt = stmt.where(Image.original_filename.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    col = getattr(Image, sort)
    rows = db.scalars(stmt.order_by(col.desc() if order == "desc" else col.asc()).limit(limit).offset(offset))
    return Page(items=[ImageOut.model_validate(r).model_dump(mode="json") for r in rows], total=total, limit=limit, offset=offset)
