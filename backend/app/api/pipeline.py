from __future__ import annotations

import csv
import io
import pickle
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from diskwise_core import clustering as core_clustering
from diskwise_core import fits_io, morphology, splits

from ..auth import get_current_user
from ..deps import get_db, get_storage
from ..models import (AuditEvent, Cluster, ClusterAssignment, ClusteringRun, FeatureExtraction, Image, Job, ModelVersion,
                      PreprocessingRun)
from ..schemas import (AnnotationIn, ClusterRequest, ExtractRequest, JobOut, ModelOut, ModelRename, Page, TrainRequest)
from ..services.report import _csv_safe
from ..workers import jobs as W

router = APIRouter(tags=["pipeline"], dependencies=[Depends(get_current_user)])

INTERNAL_METRICS_NOTE = ("Silhouette/Davies-Bouldin/Calinski-Harabasz are internal geometric measures computed in the "
                         "clustered space. They are not accuracy and do not show clusters are physically meaningful.")


def _job(db, kind, **kw):
    job = Job(kind=kind, owner_id=db.info.get("owner_id"), **kw)
    db.add(job)
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="analysis.job_queued",
                       detail={"kind": kind, "dataset_id": kw.get("dataset_id")}))
    db.commit()
    return job


def _need(db, model, pk, label):
    obj = db.scalar(select(model).where(model.id == pk, model.owner_id == db.info.get("owner_id")))
    if not obj:
        raise HTTPException(404, f"{label} not found")
    return obj


@router.get("/api/preprocessing-runs")
def list_preprocessing_runs(db: Session = Depends(get_db)):
    rows = db.scalars(select(PreprocessingRun).where(PreprocessingRun.owner_id == db.info.get("owner_id")).order_by(PreprocessingRun.id.desc()).limit(200))
    return [{"id": r.id, "job_id": r.job_id, "dataset_id": r.dataset_id, "n_images": r.n_images, "config": r.config,
             "n_warnings": len(r.warnings or []), "created_at": r.created_at} for r in rows]


@router.get("/api/features")
def list_feature_extractions(db: Session = Depends(get_db)):
    owner = db.info.get("owner_id")
    rows = db.scalars(select(FeatureExtraction).where(FeatureExtraction.owner_id == owner).order_by(FeatureExtraction.id.desc()).limit(200))
    out = []
    for r in rows:
        mv = db.get(ModelVersion, r.model_version_id)
        pre = db.get(PreprocessingRun, r.preprocessing_run_id)
        n_runs = db.scalar(select(func.count()).select_from(ClusteringRun).where(
            ClusteringRun.feature_extraction_id == r.id, ClusteringRun.owner_id == owner)) or 0
        out.append({"id": r.id, "job_id": r.job_id, "preprocessing_run_id": r.preprocessing_run_id, "model_version_id": r.model_version_id,
                    "model_name": mv.name if mv else None, "dataset_id": pre.dataset_id if pre else None,
                    "n_images": r.n_images, "latent_dim": r.latent_dim, "n_clustering_runs": n_runs, "created_at": r.created_at})
    return out


@router.delete("/api/features/{feature_id}", status_code=204)
def delete_feature_extraction(feature_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Removes a feature extraction, its array file and its job record. Refused while clustering runs depend on it."""
    fe = _need(db, FeatureExtraction, feature_id, "Feature extraction")
    owner = db.info.get("owner_id")
    n_runs = db.scalar(select(func.count()).select_from(ClusteringRun).where(
        ClusteringRun.feature_extraction_id == fe.id, ClusteringRun.owner_id == owner)) or 0
    if n_runs:
        raise HTTPException(409, f"{n_runs} clustering run(s) use these features; delete those analyses first (Analysis history)")
    key, job = fe.storage_key, db.scalar(select(Job).where(Job.id == fe.job_id, Job.owner_id == owner))
    db.add(AuditEvent(user_id=owner, action="features.deleted", detail={"feature_extraction_id": fe.id}))
    db.delete(fe)
    if job is not None and job.status not in ("queued", "running", "cancelling"):
        db.delete(job)
    db.commit()
    storage.remove("processed", key, ".npz")


# ---- training / models -----------------------------------------------------
@router.post("/api/training/start", response_model=JobOut, status_code=202)
def start_training(body: TrainRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                   storage=Depends(get_storage)):
    run = _need(db, PreprocessingRun, body.preprocessing_run_id, "Preprocessing run")
    if run.config["target_size"] % 16:
        raise HTTPException(422, "Model requires image size divisible by 16")
    if run.n_images < 4:
        raise HTTPException(422, "At least 4 preprocessed images are required to train a model")
    try:
        W.get_train_fn()                       # imports PyTorch lazily
        if body.device == "cuda" and not W.cuda_available():
            raise HTTPException(422, "device='cuda' was requested but no CUDA device is available; choose 'auto' or 'cpu'")
    except ImportError:
        raise HTTPException(503, "PyTorch is not installed on this server, so models cannot be trained here")
    job = _job(db, "training", dataset_id=run.dataset_id, params=body.model_dump())
    bg.add_task(W.run_training, request.app.state.session_factory, storage, job.id)
    return job


@router.get("/api/training/{job_id}/status", response_model=JobOut)
def training_status(job_id: int, db: Session = Depends(get_db)):
    job = _need(db, Job, job_id, "Training job")
    if job.kind != "training":
        raise HTTPException(404, "Training job not found")
    return job


@router.post("/api/training/{job_id}/cancel", response_model=JobOut)
def cancel_training(job_id: int, db: Session = Depends(get_db)):
    from .jobs import apply_cancel
    return apply_cancel(db, training_status(job_id, db))


@router.get("/api/models", response_model=Page)
def list_models(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(ModelVersion).where(ModelVersion.owner_id == db.info.get("owner_id"))) or 0
    rows = db.scalars(select(ModelVersion).where(ModelVersion.owner_id == db.info.get("owner_id")).order_by(ModelVersion.id.desc()).limit(limit).offset(offset))
    return Page(items=[ModelOut.model_validate(m).model_dump(mode="json") for m in rows], total=total, limit=limit, offset=offset)


@router.get("/api/models/{model_id}", response_model=ModelOut)
def get_model(model_id: int, db: Session = Depends(get_db)):
    return _need(db, ModelVersion, model_id, "Model")


@router.patch("/api/models/{model_id}", response_model=ModelOut)
def rename_model(model_id: int, body: ModelRename, db: Session = Depends(get_db)):
    mv = _need(db, ModelVersion, model_id, "Model")
    old, mv.name = mv.name, body.name.strip()
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="model.renamed", detail={"model_id": mv.id, "from": old, "to": mv.name}))
    db.commit()
    return mv


@router.delete("/api/models/{model_id}", status_code=204)
def delete_model(model_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Deletes a model and its checkpoint file. Refused while feature extractions still depend on it."""
    mv = _need(db, ModelVersion, model_id, "Model")
    owner_id = db.info.get("owner_id")
    dependents = db.scalar(select(func.count()).select_from(FeatureExtraction).where(
        FeatureExtraction.model_version_id == mv.id, FeatureExtraction.owner_id == owner_id)) or 0
    if dependents:
        raise HTTPException(409, f"{dependents} feature extraction(s) were computed with this model; delete them first")
    key = mv.storage_key
    db.add(AuditEvent(user_id=owner_id, action="model.deleted", detail={"model_id": mv.id, "name": mv.name}))
    db.delete(mv)                              # validation runs for this model are removed by the FK cascade
    db.commit()
    storage.remove("models", key, ".pt")
    storage.remove("models", key, ".json")


# ---- feature extraction ----------------------------------------------------
@router.post("/api/features/extract", response_model=JobOut, status_code=202)
def extract_features(body: ExtractRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                     storage=Depends(get_storage)):
    run = _need(db, PreprocessingRun, body.preprocessing_run_id, "Preprocessing run")
    mv = _need(db, ModelVersion, body.model_version_id, "Model")
    if run.config["target_size"] != mv.img_size:
        raise HTTPException(422, f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}")
    job = _job(db, "feature_extraction", dataset_id=run.dataset_id, params=body.model_dump())
    bg.add_task(W.run_feature_extraction, request.app.state.session_factory, storage, job.id)
    return job


def _fe_for_job(db, job_id) -> FeatureExtraction:
    fe = db.scalar(select(FeatureExtraction).where(FeatureExtraction.job_id == job_id, FeatureExtraction.owner_id == db.info.get("owner_id")))
    if not fe:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
        raise HTTPException(404 if not job else 409, "Job not found" if not job else f"Features not available (job {job.status})")
    return fe


def _feature_warnings(f: np.ndarray) -> list[str]:
    warns = []
    n_const = int((f.std(0) < 1e-8).sum())
    if n_const:
        warns.append(f"{n_const} of {f.shape[1]} latent dimensions are constant; the model may have collapsed (dead units).")
    if f.shape[0] < 10:
        warns.append("Fewer than 10 images: clustering requires at least 10.")
    if f.shape[0] > 1 and float(np.mean(np.abs(f - f.mean(0)).max(axis=1) < 1e-6)) > 0.5:
        warns.append("Most embeddings are nearly identical; clusters will not be meaningful.")
    return warns


@router.get("/api/features/{job_id}")
def feature_summary(job_id: int, preview_rows: int = Query(5, ge=0, le=50), db: Session = Depends(get_db),
                    storage=Depends(get_storage)):
    fe = _fe_for_job(db, job_id)
    f = np.load(storage.path("processed", fe.storage_key, ".npz"))["features"]
    return {"feature_extraction_id": fe.id, "model_version_id": fe.model_version_id, "n_images": fe.n_images,
            "latent_dim": fe.latent_dim, "image_ids": fe.image_ids[:preview_rows],
            "preview": f[:preview_rows].tolist(),
            "stats": {"mean": float(f.mean()), "std": float(f.std()), "min": float(f.min()), "max": float(f.max()),
                      "per_dim_std_min": float(f.std(0).min()), "n_constant_dims": int((f.std(0) < 1e-8).sum())},
            "warnings": _feature_warnings(f)}


@router.get("/api/features/{job_id}/csv")
def feature_csv(job_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    fe = _fe_for_job(db, job_id)
    f = np.load(storage.path("processed", fe.storage_key, ".npz"))["features"]
    names = {i.id: i.original_filename for i in db.scalars(select(Image).where(Image.id.in_(fe.image_ids), Image.owner_id == db.info.get("owner_id")))}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["image_id", "filename"] + [f"z{i}" for i in range(f.shape[1])])
    for iid, row in zip(fe.image_ids, f):
        w.writerow([iid, _csv_safe(names.get(iid, ""))] + [f"{v:.7g}" for v in row])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=features.csv"})


# ---- clustering ------------------------------------------------------------
MIN_CLUSTER_IMAGES = 10


def _require_enough_images(fe: FeatureExtraction, what: str) -> None:
    if fe.n_images < MIN_CLUSTER_IMAGES:
        raise HTTPException(422, f"{what} needs at least {MIN_CLUSTER_IMAGES} images, but this feature extraction has {fe.n_images}. "
                                 "Add more images to the dataset, then preprocess, train and extract features again.")


@router.post("/api/clustering/run", response_model=JobOut, status_code=202)
def run_clustering(body: ClusterRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                   storage=Depends(get_storage)):
    fe = _need(db, FeatureExtraction, body.feature_extraction_id, "Feature extraction")
    _require_enough_images(fe, "Clustering")
    pre = db.get(PreprocessingRun, fe.preprocessing_run_id)
    job = _job(db, "clustering", dataset_id=pre.dataset_id if pre else None, params=body.model_dump())
    bg.add_task(W.run_clustering_job, request.app.state.session_factory, storage, job.id)
    return job


def _run_for_job(db, job_id) -> ClusteringRun:
    cr = db.scalar(select(ClusteringRun).where(ClusteringRun.job_id == job_id, ClusteringRun.owner_id == db.info.get("owner_id")))
    if not cr:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
        raise HTTPException(404 if not job else 409, "Job not found" if not job else f"Results not available (job {job.status}"
                            + (f": {job.error}" if job.error else "") + ")")
    return cr


@router.get("/api/clustering/{job_id}/results")
def clustering_results(job_id: int, label: int | None = None, limit: int = Query(100, ge=1, le=1000),
                       offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    cr = _run_for_job(db, job_id)
    stmt = select(ClusterAssignment, Image.original_filename).join(Image, Image.id == ClusterAssignment.image_id) \
        .where(ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.owner_id == db.info.get("owner_id"))
    if label is not None:
        stmt = stmt.where(ClusterAssignment.label == label)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(ClusterAssignment.image_id).limit(limit).offset(offset)).all()
    return {"clustering_run_id": cr.id, "config": cr.config, "metrics": cr.metrics, "metrics_note": INTERNAL_METRICS_NOTE,
            "stability": cr.stability, "pca_explained_variance": cr.pca_explained_variance,
            "clusters": [{"id": c.id, "label": c.label, "size": c.size, "annotation": c.annotation} for c in cr.clusters],
            "assignments": {"total": total, "limit": limit, "offset": offset,
                            "items": [{"image_id": a.image_id, "filename": n, "label": a.label, "probability": a.probability,
                                       "umap": [a.umap_x, a.umap_y] + ([a.umap_z] if a.umap_z is not None else [])}
                                      for a, n in rows]}}


def _external_result(db: Session, job_id: int, pattern: str):
    """ARI/NMI/purity of a clustering run against a reference grouping derived from filenames via a regex.
    The reference is only as meaningful as the pattern; it is never used for training."""
    try:
        splits.compile_pattern(pattern)          # bounded length, needs one capture group
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    cr = _run_for_job(db, job_id)
    rows = db.execute(select(ClusterAssignment.label, Image.original_filename)
                      .join(Image, Image.id == ClusterAssignment.image_id)
                      .where(ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.owner_id == db.info.get("owner_id"))).all()
    labels = np.array([r[0] for r in rows])
    try:                                          # evaluated with a per-match timeout (no catastrophic backtracking)
        ref = np.array(splits.group_keys([r[1] for r in rows], pattern))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return cr, {"pattern": pattern, "n_reference_groups": int(len(set(ref))), **core_clustering.external_metrics(labels, ref),
                "note": "Reference labels come from the supplied filename pattern. Valid only if that pattern encodes a "
                        "physically meaningful property. Internal metrics and this score are not planet-detection performance."}


@router.get("/api/clustering/{job_id}/external")
def external_validation(job_id: int, pattern: str = Query(splits.DEFAULT_PATTERN, max_length=200), db: Session = Depends(get_db)):
    """Compute only; nothing is stored. Use POST /api/validation/external to keep the comparison."""
    return _external_result(db, job_id, pattern)[1]


# NOTE: the static path must be registered before '/api/clusters/{cluster_id}', otherwise it is shadowed (422).
@router.get("/api/clusters/compare")
def compare_clusters(cluster_ids: list[int] = Query(..., min_length=2, max_length=2),
                     db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Compare two clusters using descriptive processed-image morphology.

    Returns means, medians, standard deviations and standardized mean
    differences. It deliberately does not report p-values or imply physical
    significance because these are clustered, non-independent observations.
    """
    if cluster_ids[0] == cluster_ids[1]:
        raise HTTPException(422, "Choose two different clusters")
    clusters = [_need(db, Cluster, cid, "Cluster") for cid in cluster_ids]
    if clusters[0].clustering_run_id != clusters[1].clustering_run_id:
        raise HTTPException(422, "Clusters must belong to the same clustering run")
    summaries = []
    for c in clusters:
        cr = _need(db, ClusteringRun, c.clustering_run_id, "Clustering run")
        fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
        run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
        bundle = np.load(storage.path("processed", run.storage_key, ".npz"))
        positions = {int(i): n for n, i in enumerate(bundle["image_ids"])}
        member_ids = db.scalars(select(ClusterAssignment.image_id).where(
            ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.label == c.label,
            ClusterAssignment.owner_id == db.info.get("owner_id"))).all()
        idx = [positions[i] for i in member_ids if i in positions]
        if not idx:
            raise HTTPException(409, f"Cluster {c.label} has no preprocessed members")
        records = [morphology.compute_legacy_features(img) for img in bundle["images"][idx]]
        keys = ["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction",
                "radial_std", "asymmetry", "n_bright_regions"]
        stats = {}
        for key in keys:
            vals = np.asarray([r[key] for r in records if r.get(key) is not None and np.isfinite(r[key])], dtype=float)
            stats[key] = {"n": int(len(vals)), "mean": float(vals.mean()), "median": float(np.median(vals)),
                          "std": float(vals.std(ddof=1)) if len(vals) > 1 else 0.0} if len(vals) else None
        summaries.append({"cluster_id": c.id, "label": c.label, "n_images": len(idx), "features": stats})
    differences = {}
    for key, a in summaries[0]["features"].items():
        b = summaries[1]["features"][key]
        if a is None or b is None:
            differences[key] = None
            continue
        pooled = float(np.sqrt((a["std"] ** 2 + b["std"] ** 2) / 2.0))
        differences[key] = {"mean_difference": a["mean"] - b["mean"],
                            "standardized_mean_difference": (a["mean"] - b["mean"]) / pooled if pooled > 1e-12 else None}
    return {"clusters": summaries, "differences": differences,
            "note": "Descriptive comparison of processed-image proxies only. Standardized differences are not hypothesis tests, and these measurements are not physical detections."}


@router.get("/api/clusters/{cluster_id}")
def get_cluster(cluster_id: int, db: Session = Depends(get_db)):
    c = _need(db, Cluster, cluster_id, "Cluster")
    members = db.execute(select(ClusterAssignment.image_id, Image.original_filename, ClusterAssignment.probability)
                         .join(Image, Image.id == ClusterAssignment.image_id)
                         .where(ClusterAssignment.clustering_run_id == c.clustering_run_id, ClusterAssignment.label == c.label, ClusterAssignment.owner_id == db.info.get("owner_id"))
                         .order_by(ClusterAssignment.probability.desc()).limit(200)).all()
    return {"id": c.id, "clustering_run_id": c.clustering_run_id, "label": c.label, "size": c.size,
            "is_noise": c.label == -1, "annotation": c.annotation,
            "members": [{"image_id": i, "filename": n, "probability": p} for i, n, p in members]}


@router.get("/api/clustering/{job_id}/radial-profiles")
def cluster_radial_profiles(job_id: int, bins: int = Query(50, ge=10, le=200), db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Mean and spread (population standard deviation) of the azimuthally averaged profile of the *preprocessed*
    members of every cluster, as in the notebook: circular annuli about the image centre, radius normalised to the
    image half-width. Noise points are left out. The unit is the preprocessed image's, not a physical radius."""
    import warnings
    cr = _run_for_job(db, job_id)
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    owner = db.info.get("owner_id")
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    images, positions = z["images"], {int(i): k for k, i in enumerate(z["image_ids"])}
    members: dict[int, list[int]] = {}
    for label, image_id in db.execute(select(ClusterAssignment.label, ClusterAssignment.image_id).where(
            ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.owner_id == owner)).all():
        if label >= 0 and int(image_id) in positions:
            members.setdefault(int(label), []).append(positions[int(image_id)])
    if not members:
        raise HTTPException(409, "No preprocessed members are available for this run")
    cluster_ids = {c.label: c.id for c in db.scalars(select(Cluster).where(Cluster.clustering_run_id == cr.id, Cluster.owner_id == owner))}
    height, width = images.shape[1:]
    centre = ((height - 1) / 2, (width - 1) / 2)
    clean = lambda a: [float(v) if np.isfinite(v) else None for v in a]          # noqa: E731 - JSON has no NaN
    radius, clusters = None, []
    for label in sorted(members):
        stack = []
        for k in members[label]:
            p = morphology.radial_profile(images[k], center=centre, n_bins=bins)
            radius = p["r_pix"] / p["params"]["r_max_pix"]
            stack.append(p["profile"])
        with warnings.catch_warnings():                                              # empty bins give NaN, not an error
            warnings.simplefilter("ignore", RuntimeWarning)
            mean, spread = np.nanmean(np.array(stack), axis=0), np.nanstd(np.array(stack), axis=0)
        clusters.append({"label": label, "cluster_id": cluster_ids.get(label), "n": len(members[label]), "mean": clean(mean), "std": clean(spread)})
    return {"job_id": job_id, "bins": bins, "radius": clean(radius), "radius_unit": "fraction of the image half-width", "clusters": clusters,
            "note": "Profiles are measured on the preprocessed images the model saw, about the image centre, so they describe shape, "
                    "not physical radii or absolute flux. Noise points are excluded. The band is one standard deviation across members."}


@router.get("/api/clusters/{cluster_id}/mean-image")
def cluster_mean_image(cluster_id: int, cmap: str = Query("inferno"), size: int = Query(256, ge=32, le=1024),
                       db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Mean of the *preprocessed* member images (what the model saw), rendered for display."""
    from ..services.preview import CMAPS, render_png
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    c = _need(db, Cluster, cluster_id, "Cluster")
    cr = _need(db, ClusteringRun, c.clustering_run_id, "Clustering run")
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    pos = {int(i): k for k, i in enumerate(z["image_ids"])}
    members = [r[0] for r in db.execute(select(ClusterAssignment.image_id).where(
        ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.label == c.label, ClusterAssignment.owner_id == db.info.get("owner_id")))]
    idx = [pos[m] for m in members if m in pos]
    if not idx:
        raise HTTPException(409, "No preprocessed images available for this cluster")
    png = render_png(z["images"][idx].mean(axis=0), "minmax", cmap, size)
    return Response(png, media_type="image/png", headers={"X-Members": str(len(idx)), "Cache-Control": "private, max-age=300"})


@router.get("/api/clusters/{cluster_id}/medoid-image")
def cluster_medoid_image(cluster_id: int, cmap: str = Query("inferno"), size: int = Query(256, ge=32, le=1024),
                         db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Render the real member nearest the cluster's latent-space centroid.

    Unlike a pixel-wise mean/median, this is an observed/preprocessed member
    image. It is a representative exemplar, not a synthetic reconstruction.
    """
    from ..services.preview import CMAPS, render_png
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    c = _need(db, Cluster, cluster_id, "Cluster")
    cr = _need(db, ClusteringRun, c.clustering_run_id, "Clustering run")
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    feature_bundle = np.load(storage.path("processed", fe.storage_key, ".npz"))
    feature_ids = [int(v) for v in feature_bundle["image_ids"]]
    feature_positions = {image_id: i for i, image_id in enumerate(feature_ids)}
    assignments = db.scalars(select(ClusterAssignment).where(
        ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.label == c.label,
        ClusterAssignment.owner_id == db.info.get("owner_id"))).all()
    member_ids = [a.image_id for a in assignments if a.image_id in feature_positions]
    if not member_ids:
        raise HTTPException(409, "No feature vectors are available for this cluster")
    vectors = feature_bundle["features"][[feature_positions[i] for i in member_ids]]
    centroid = vectors.mean(axis=0)
    selected_pos = int(np.argmin(np.linalg.norm(vectors - centroid, axis=1)))
    image_id = member_ids[selected_pos]
    image_bundle = np.load(storage.path("processed", run.storage_key, ".npz"))
    image_positions = {int(v): i for i, v in enumerate(image_bundle["image_ids"])}
    if image_id not in image_positions:
        raise HTTPException(409, "Representative image is missing from preprocessing artifacts")
    png = render_png(image_bundle["images"][image_positions[image_id]], "minmax", cmap, size)
    return Response(png, media_type="image/png", headers={
        "X-Representative-Image": str(image_id), "X-Representative-Method": "latent-centroid-medoid",
        "Cache-Control": "private, max-age=300"})


@router.get("/api/clusters/{cluster_id}/morphology-summary")
def cluster_morphology_summary(cluster_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Notebook-style cluster feature summaries and mean radial profile (processed-image units)."""
    c = _need(db, Cluster, cluster_id, "Cluster")
    cr = _need(db, ClusteringRun, c.clustering_run_id, "Clustering run")
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    positions = {int(image_id): i for i, image_id in enumerate(z["image_ids"])}
    member_ids = db.scalars(select(ClusterAssignment.image_id).where(
        ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.label == c.label,
        ClusterAssignment.owner_id == db.info.get("owner_id"))).all()
    idx = [positions[i] for i in member_ids if i in positions]
    if not idx:
        raise HTTPException(409, "No preprocessed members are available")
    images = z["images"][idx]
    records = [morphology.compute_legacy_features(img) for img in images]
    keys = ["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction",
            "radial_std", "asymmetry", "n_bright_regions"]
    stats = {}
    for key in keys:
        values = np.asarray([r[key] for r in records if r.get(key) is not None and np.isfinite(r[key])], dtype=float)
        stats[key] = ({"mean": float(values.mean()), "std": float(values.std()),
                       "median": float(np.median(values))} if len(values) else None)
    profiles = np.stack([morphology.radial_profile(img, center=((img.shape[0]-1)/2, (img.shape[1]-1)/2),
                                                    n_bins=50)["profile"] for img in images])
    mean_profile = np.nanmean(profiles, axis=0)
    std_profile = np.nanstd(profiles, axis=0)
    radius = ((np.arange(50, dtype=float) + 0.5) / 50.0)
    return {"cluster_id": c.id, "label": c.label, "n_images": len(idx), "features": stats,
            "feature_units_note": morphology.LEGACY_UNITS_NOTE,
            "radial_profile": {"radius_normalized": radius.tolist(),
                               "mean": [None if not np.isfinite(v) else float(v) for v in mean_profile],
                               "std": [None if not np.isfinite(v) else float(v) for v in std_profile]},
            "interpretation_note": "These are descriptive statistics of processed images. Fixed annuli and connected bright regions are proxies, not physical ring/planet detections."}


@router.get("/api/clusters/{cluster_id}/median-image")
def cluster_median_image(cluster_id: int, cmap: str = Query("inferno"), size: int = Query(256, ge=32, le=1024),
                         db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Pixel-wise median of the preprocessed cluster members."""
    from ..services.preview import CMAPS, render_png
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    c = _need(db, Cluster, cluster_id, "Cluster")
    cr = _need(db, ClusteringRun, c.clustering_run_id, "Clustering run")
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    positions = {int(image_id): i for i, image_id in enumerate(z["image_ids"])}
    member_ids = db.scalars(select(ClusterAssignment.image_id).where(
        ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.label == c.label,
        ClusterAssignment.owner_id == db.info.get("owner_id"))).all()
    idx = [positions[i] for i in member_ids if i in positions]
    if not idx:
        raise HTTPException(409, "No preprocessed members are available")
    return Response(render_png(np.median(z["images"][idx], axis=0), "minmax", cmap, size), media_type="image/png",
                    headers={"X-Members": str(len(idx)), "Cache-Control": "private, max-age=300"})


@router.patch("/api/clusters/{cluster_id}")
def annotate_cluster(cluster_id: int, body: AnnotationIn, db: Session = Depends(get_db)):
    c = _need(db, Cluster, cluster_id, "Cluster")
    c.annotation = body.annotation          # researcher-written interpretation; never auto-generated
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="cluster.annotation_updated",
                       detail={"cluster_id": c.id, "clustering_run_id": c.clustering_run_id}))
    db.commit()
    return {"id": c.id, "annotation": c.annotation}


# ---- morphology (on demand, parameters echoed for reproducibility) --------
@router.get("/api/images/{image_id}/morphology")
def image_morphology(image_id: int, n_bins: int = Query(60, ge=10, le=300), inclination_deg: float | None = Query(None, ge=0, lt=85),
                     pa_deg: float | None = Query(None, ge=-180, le=360), center_y: float | None = None,
                     center_x: float | None = None, prominence_frac: float = Query(0.05, gt=0, lt=1),
                     db: Session = Depends(get_db), storage=Depends(get_storage)):
    if (inclination_deg is None) != (pa_deg is None):
        raise HTTPException(422, "Provide inclination_deg and pa_deg together, or neither")
    if (center_y is None) != (center_x is None):
        raise HTTPException(422, "Provide center_y and center_x together, or neither")
    rec = _need(db, Image, image_id, "Image")
    loaded = fits_io.load_fits(storage.path("raw", rec.storage_key, ".fits"), layer=rec.layer_used or 0)
    img = np.nan_to_num(loaded.image)
    scale = loaded.metadata.get("pixel_scale_arcsec")
    prof = morphology.radial_profile(img, None if center_y is None else (center_y, center_x), n_bins=n_bins,
                                     inclination_deg=inclination_deg, pa_deg=pa_deg, pixel_scale_arcsec=scale)
    r = prof["r_arcsec"] if prof["r_arcsec"] is not None else prof["r_pix"]
    cand = morphology.find_ring_gap_candidates(r, prof["profile"], prominence_frac=prominence_frac)
    warnings = list(loaded.warnings) + prof["warnings"]
    if inclination_deg is None:
        warnings.append("Inclination/position angle not supplied (not read from headers); results are not de-projected.")
    unit = loaded.metadata.get("bunit")
    return {"image_id": image_id, "radius_unit": "arcsec" if scale else "pixel", "intensity_unit": unit or "unknown",
            "pixel_sum": float(img.sum()), "peak": float(img.max()),
            "pixel_sum_note": "Sum of pixel values in the file's units; not integrated flux unless converted using the beam area.",
            "center_yx": prof["center_yx"], "radial_profile": {"r": [float(x) for x in r], "intensity": [None if np.isnan(v) else float(v) for v in prof["profile"]]},
            "bright_region_count": morphology.count_bright_regions(img), "candidates": cand,
            "parameters": prof["params"] | {"prominence_frac": prominence_frac}, "warnings": warnings}


# ---- new-data inference ----------------------------------------------------
@router.post("/api/inference/predict")
def predict_new_data(
    request: Request,
    clustering_job_id: int = Query(..., ge=1),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    storage=Depends(get_storage),
):
    """Assign uploaded FITS files to an existing fitted clustering run.

    This is approximate prediction, not discovery of new clusters. Only internally
    generated, owner-scoped model artifacts are loaded.
    """
    from dataclasses import fields
    from pathlib import Path
    from sklearn.preprocessing import normalize
    from ..models import ClusteringRun
    from ..services.storage import safe_display_name

    job = _need(db, Job, clustering_job_id, "Clustering job")
    if job.kind != "clustering" or job.status != "completed":
        raise HTTPException(409, "Choose a completed clustering job")
    artifact_key = (job.result or {}).get("pipeline_artifact_key")
    if not artifact_key:
        raise HTTPException(409, "This clustering run predates saved inference artifacts. Run clustering again to enable inference.")
    cr = db.scalar(select(ClusteringRun).where(ClusteringRun.job_id == job.id, ClusteringRun.owner_id == db.info.get("owner_id")))
    if not cr:
        raise HTTPException(404, "Clustering run not found")
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    mv = _need(db, ModelVersion, fe.model_version_id, "Model")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    settings = request.app.state.settings
    if not files or len(files) > settings.max_files_per_request:
        raise HTTPException(422, f"Upload between 1 and {settings.max_files_per_request} FITS files")

    artifact_path = storage.path("models", artifact_key, ".pkl")
    try:
        # Trusted server-generated artifact only; never accept pickle files from uploads.
        with open(artifact_path, "rb") as f:
            fitted = pickle.load(f)
    except Exception as exc:
        raise HTTPException(500, "Saved clustering artifact could not be loaded; re-run clustering.") from exc

    from diskwise_core.preprocessing import PreprocessConfig, preprocess
    from diskwise_core.morphology import compute_legacy_features, radial_profile, find_ring_gap_candidates
    cfg_fields = {f.name for f in fields(PreprocessConfig)}
    cfg = PreprocessConfig(**{k: v for k, v in run.config.items() if k in cfg_fields})
    staged, processed, names, warnings = [], [], [], []
    try:
        for upload in files:
            display = safe_display_name(upload.filename)
            if Path(display).suffix.lower() not in {".fits", ".fit", ".fts"}:
                raise HTTPException(415, f"Unsupported file type: {display}. Upload FITS files only.")
            content = upload.file.read(settings.max_upload_bytes + 1)
            if not content or len(content) > settings.max_upload_bytes:
                raise HTTPException(413, f"File {display} is empty or exceeds the upload limit")
            key = storage.new_key()
            path = storage.path("staging", key, ".fits")
            path.write_bytes(content)
            staged.append(key)
            loaded = fits_io.load_fits(path, layer=int(run.config.get("layer", 0)))
            result = preprocess(loaded.image, cfg)
            processed.append(result.image)
            names.append(display)
            warnings.append(loaded.warnings + result.warnings)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, f"Could not process uploaded FITS file: {W.scrub_error(exc, 300)}") from exc
    finally:
        # Remove temporary upload bytes whether processing succeeds or fails.
        for key in staged:
            storage.remove("staging", key, ".fits")

    try:
        embed_fn, info = W.get_model_loader()(storage.path("models", mv.storage_key, ".pt"))
        latent = normalize(np.asarray(embed_fn(np.stack(processed)), dtype=np.float32), norm="l2")
        pca_space = fitted["pca"].transform(latent)
        umap_space = fitted["umap"].transform(pca_space)
        cluster_space = umap_space if fitted["config"].get("cluster_space", "umap") == "umap" else pca_space
        import hdbscan
        labels, probabilities = hdbscan.approximate_predict(fitted["hdbscan"], cluster_space)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"Inference failed: {W.scrub_error(exc, 400)}") from exc

    results = []
    for i, image in enumerate(processed):
        feats = compute_legacy_features(image)
        # Profiles here are in the preprocessed image grid; physical radius is unavailable.
        prof = radial_profile(image, n_bins=50)
        candidates = find_ring_gap_candidates(prof["r_pix"], prof["profile"])
        results.append({"filename": names[i], "cluster": int(labels[i]),
                        "cluster_label": "Noise" if int(labels[i]) < 0 else f"Cluster {int(labels[i])}",
                        "membership_strength": float(probabilities[i]),
                        "umap": [float(umap_space[i, 0]), float(umap_space[i, 1])],
                        "morphology": {k: v for k, v in feats.items() if k != "units_note"},
                        "morphology_units_note": feats["units_note"],
                        "radial_profile": {"radius_pixel": [float(v) for v in prof["r_pix"]],
                                           "intensity": [None if not np.isfinite(v) else float(v) for v in prof["profile"]]},
                        "ring_gap_candidates": candidates, "warnings": warnings[i]})
    return {"clustering_job_id": clustering_job_id, "model_version_id": mv.id, "n_files": len(results),
            "prediction_method": "HDBSCAN approximate_predict against the saved fitted clustering; no new clusters are discovered.",
            "scientific_caution": "Morphology and cluster assignments are exploratory. They are not planet detections or validated planet classifications.",
            "results": results}


# ---- validation & evaluation ----------------------------------------------
from ..models import Dataset, ValidationRun  # noqa: E402
from ..schemas import ExternalRequest, HeldoutRequest, SensitivityRequest, ValidationRequest  # noqa: E402


@router.post("/api/validation/run", response_model=JobOut, status_code=202)
def run_validation(body: ValidationRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                   storage=Depends(get_storage)):
    run = _need(db, PreprocessingRun, body.preprocessing_run_id, "Preprocessing run")
    mv = _need(db, ModelVersion, body.model_version_id, "Model")
    if run.config["target_size"] != mv.img_size:
        raise HTTPException(422, f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}")
    job = _job(db, "validation", dataset_id=run.dataset_id, params=body.model_dump())
    bg.add_task(W.run_validation, request.app.state.session_factory, storage, job.id)
    return job


@router.post("/api/validation/heldout", response_model=JobOut, status_code=202)
def run_heldout(body: HeldoutRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                storage=Depends(get_storage)):
    run = _need(db, PreprocessingRun, body.preprocessing_run_id, "Held-out preprocessing run")
    mv = _need(db, ModelVersion, body.model_version_id, "Model")
    if run.config["target_size"] != mv.img_size:
        raise HTTPException(422, f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}")
    if mv.dataset_id is None or mv.preprocessing_run_id is None:
        raise HTTPException(422, "This model has no recorded training dataset, so held-out status cannot be established.")
    if run.dataset_id == mv.dataset_id:
        raise HTTPException(422, "Choose a preprocessing run from a different dataset than the one this model was trained on.")
    job = _job(db, "heldout", dataset_id=run.dataset_id, params=body.model_dump())
    bg.add_task(W.run_heldout_evaluation, request.app.state.session_factory, storage, job.id)
    return job


@router.post("/api/validation/external")
def record_external_validation(body: ExternalRequest, db: Session = Depends(get_db)):
    """Compare a clustering run with a filename-derived reference grouping and keep the result with its pattern,
    so the checklist can show that the comparison was actually done. Computed immediately; no background work."""
    cr, result = _external_result(db, body.clustering_job_id, body.pattern)
    fe = db.get(FeatureExtraction, cr.feature_extraction_id)
    pre = db.get(PreprocessingRun, fe.preprocessing_run_id)
    now = datetime.now(timezone.utc)
    job = _job(db, "external", dataset_id=pre.dataset_id, params=body.model_dump())
    job.status, job.progress, job.started_at, job.finished_at = "completed", 1.0, now, now
    job.result = {k: result[k] for k in ("n_reference_groups", "ari", "nmi", "purity")}
    run = ValidationRun(owner_id=db.info.get("owner_id"), job_id=job.id, model_version_id=fe.model_version_id,
                        preprocessing_run_id=fe.preprocessing_run_id, kind="external",
                        params={"clustering_job_id": body.clustering_job_id, "pattern": body.pattern}, results=result)
    db.add(run)
    db.commit()
    return {**result, "validation_run_id": run.id, "job_id": job.id}


@router.post("/api/validation/sensitivity", response_model=JobOut, status_code=202)
def run_sensitivity(body: SensitivityRequest, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                    storage=Depends(get_storage)):
    fe = _need(db, FeatureExtraction, body.feature_extraction_id, "Feature extraction")
    _require_enough_images(fe, "The sensitivity check")
    if any(m < 2 or m >= fe.n_images for m in body.min_cluster_sizes):
        raise HTTPException(422, f"min_cluster_size values must be between 2 and {fe.n_images - 1}")
    pre = db.get(PreprocessingRun, fe.preprocessing_run_id)
    job = _job(db, "sensitivity", dataset_id=pre.dataset_id if pre else None, params=body.model_dump())
    bg.add_task(W.run_sensitivity, request.app.state.session_factory, storage, job.id)
    return job


@router.get("/api/validation/results")
def validation_results(model_version_id: int | None = None, db: Session = Depends(get_db)):
    stmt = select(ValidationRun).where(ValidationRun.owner_id == db.info.get("owner_id")).order_by(ValidationRun.id.desc()).limit(200)
    if model_version_id is not None:
        stmt = stmt.where(ValidationRun.model_version_id == model_version_id)
    return [{"id": v.id, "job_id": v.job_id, "model_version_id": v.model_version_id, "preprocessing_run_id": v.preprocessing_run_id,
             "kind": v.kind, "params": v.params, "results": v.results, "created_at": v.created_at} for v in db.scalars(stmt)]


@router.get("/api/validation/checklist")
def validation_checklist(db: Session = Depends(get_db)):
    """Derived from what is actually stored. Anything not evidenced here is reported as pending."""
    done = {k for (k,) in db.execute(select(ValidationRun.kind).where(ValidationRun.owner_id == db.info.get("owner_id")).distinct())}
    val_split = any((m.training_summary or {}).get("n_val", 0) > 0 for m in db.scalars(select(ModelVersion).where(ModelVersion.owner_id == db.info.get("owner_id"))))
    stable = any(r.stability for r in db.scalars(select(ClusteringRun).where(ClusteringRun.owner_id == db.info.get("owner_id"))))
    sens = db.scalar(select(func.count()).select_from(Job).where(Job.kind == "sensitivity", Job.status == "completed", Job.owner_id == db.info.get("owner_id"))) or 0
    observed = db.scalar(select(func.count()).select_from(ClusteringRun)
                         .join(FeatureExtraction, FeatureExtraction.id == ClusteringRun.feature_extraction_id)
                         .join(PreprocessingRun, PreprocessingRun.id == FeatureExtraction.preprocessing_run_id)
                         .join(Dataset, Dataset.id == PreprocessingRun.dataset_id).where(Dataset.source == "observed", ClusteringRun.owner_id == db.info.get("owner_id"))) or 0
    n_observed = db.scalar(select(func.count()).select_from(Dataset).where(Dataset.source == "observed", Dataset.owner_id == db.info.get("owner_id"))) or 0
    def item(key, label, status, detail):
        return {"key": key, "label": label, "status": status, "detail": detail}
    st = lambda ok: "completed" if ok else "pending"
    return [
        item("group_split", "Simulation-level train/validation split", st(val_split), "A model was trained with a prefix-grouped validation split." if val_split else "No model has been trained with a validation split. In Models & pipeline, set the validation fraction above 0 before training."),
        item("independent_test", "Independent test dataset", st("heldout" in done), "A model was evaluated on a dataset different from its training dataset." if "heldout" in done else "No evaluation on a separate dataset has been run."),
        item("rotation", "Rotation robustness", st("rotation" in done), "Embedding consistency under rotation."),
        item("noise", "Noise robustness", st("noise" in done), "Embedding consistency under added Gaussian noise."),
        item("brightness", "Brightness robustness", st("brightness" in done), "Embedding consistency under brightness scaling."),
        item("resolution", "Resolution sensitivity", st("resolution" in done), "Embedding consistency after 2x degradation."),
        item("cluster_stability", "Clustering stability across seeds", st(stable), "At least one clustering run included the seed-stability check."),
        item("hdbscan_sensitivity", "HDBSCAN parameter sensitivity", st(sens), "A min_cluster_size / min_samples sweep has completed." if sens else "No parameter sweep has been run."),
        item("simulation_truth", "Comparison with known simulation properties", st("external" in done), "A clustering run was compared with a reference grouping you defined from filenames." if "external" in done else "No clustering run has been compared with a reference grouping yet."),
        item("real_data", "Real ALMA data evaluation", st(observed > 0), "A clustering run exists on a dataset marked 'observed'. This shows the pipeline ran on real data, not that results are validated." if observed else (
            f"{n_observed} dataset(s) marked 'observed' have no clustering run yet. Preprocess one, extract features with a trained model, then cluster."
            if n_observed else "No dataset is marked 'observed'. This check needs a clustering run on real observations; create a dataset with source 'Observed'.")),
    ]


@router.get("/api/clustering")
def list_clustering_runs(db: Session = Depends(get_db)):
    out = []
    for r in db.scalars(select(ClusteringRun).where(ClusteringRun.owner_id == db.info.get("owner_id")).order_by(ClusteringRun.id.desc()).limit(100)):
        m = r.metrics
        out.append({"id": r.id, "job_id": r.job_id, "feature_extraction_id": r.feature_extraction_id, "created_at": r.created_at,
                    "n_clusters": m.get("n_clusters"), "noise_fraction": m.get("noise_fraction"), "silhouette": m.get("silhouette"),
                    "davies_bouldin": m.get("davies_bouldin"), "space": m.get("space"), "seed": r.config.get("seed"),
                    "min_cluster_size": r.config.get("min_cluster_size"),
                    "stability_ari_mean": r.stability["pairwise_ari_mean"] if r.stability else None})
    return out


# ---- reports ---------------------------------------------------------------
@router.get("/api/analysis/{job_id}/report")
def analysis_report(job_id: int, format: str = Query("json", pattern="^(json|csv|html|pdf|png)$"), db: Session = Depends(get_db)):
    from ..services import report as R
    _need(db, Job, job_id, "Job")
    rep = R.build_report(db, job_id)
    if rep is None:
        job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == db.info.get("owner_id")))
        raise HTTPException(404 if not job else 409, "Job not found" if not job else "No clustering results for this job")
    name = f"diskwise_report_job{job_id}"
    if format == "json":
        return Response(__import__("json").dumps(rep, default=str, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f"attachment; filename={name}.json"})
    body, mt = {"csv": (lambda: R.to_csv(rep), "text/csv"), "html": (lambda: R.to_html(rep), "text/html"),
                "pdf": (lambda: R.to_pdf(rep), "application/pdf"), "png": (lambda: R.umap_png(rep), "image/png")}[format]
    return Response(body(), media_type=mt, headers={"Content-Disposition": f"attachment; filename={name}.{format}",
                                                    "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'"})
