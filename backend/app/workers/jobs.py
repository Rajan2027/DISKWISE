"""Background job bodies. Each opens its own DB session."""
from __future__ import annotations

import functools
import platform
import re
import threading
from importlib import metadata as md
from dataclasses import asdict
from datetime import datetime, timezone

import astropy
import numpy as np

import diskwise_core
from diskwise_core import fits_io, preprocessing

from ..models import Dataset, Image, Job, PreprocessingRun
from ..services.storage import Storage


_PATH_RE = re.compile(r"(?:/[\w.\-]+){2,}/(?:raw|processed|staging|models)/[\w.\-]+")
_ANY_ABS_PATH = re.compile(r"(?<![\w:])/(?:[\w.\-]+/){2,}[\w.\-]+")


def scrub_error(exc_or_text, limit: int = 1000) -> str:
    """Error text safe to show to users: absolute server paths are replaced, length is bounded."""
    text = str(exc_or_text)
    text = _PATH_RE.sub("<storage>/…", text)
    text = _ANY_ABS_PATH.sub("<path>", text)
    return text[:limit]


# Heavy jobs share one process with the API; bound how many run at once (others wait their turn).
_JOB_SLOTS = threading.BoundedSemaphore(2)


def configure_concurrency(n: int) -> None:
    global _JOB_SLOTS
    _JOB_SLOTS = threading.BoundedSemaphore(max(1, n))


def limited(fn):
    """Run a job body only while holding a concurrency slot."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        slots = _JOB_SLOTS
        with slots:
            return fn(*args, **kwargs)
    return wrapper


def versions() -> dict:
    return {"python": platform.python_version(), "numpy": np.__version__, "astropy": astropy.__version__,
            "diskwise_core": diskwise_core.__version__}


def _now():
    return datetime.now(timezone.utc)


@limited
def run_preprocessing(session_factory, storage: Storage, job_id: int) -> None:
    db = session_factory()
    key = None
    try:
        job = _begin(db, job_id, "preprocessing")               # honours a cancel issued while the job was still queued
        if job is None:
            return
        p = job.params

        _owned(db, Dataset, job.dataset_id, job.owner_id, "Dataset")

        cfg = preprocessing.config_for_preset(p["preset"], p["target_size"])

        images = (
            db.query(Image)
            .filter(
                Image.dataset_id == job.dataset_id,
                Image.owner_id == job.owner_id,
            )
            .order_by(Image.id)
            .all()
        )
        if not images:
            raise ValueError("Dataset contains no images.")
        arrays, ids, failed, warns = [], [], [], []
        for n, rec in enumerate(images, 1):
            _check_cancel(db, job)
            try:
                loaded = fits_io.load_fits(storage.path("raw", rec.storage_key, ".fits"), layer=p["layer"])
                res = preprocessing.preprocess(loaded.image, cfg)
                arrays.append(res.image); ids.append(rec.id)
                warns += [f"{rec.original_filename}: {w}" for w in res.warnings]
            except Exception as exc:                       # one bad file must not sink the run
                failed.append({"image_id": rec.id, "filename": rec.original_filename, "error": scrub_error(exc, 300)})
            job.progress = n / len(images)
            db.commit()
        if not arrays:
            raise ValueError("No image could be preprocessed.")
        _check_cancel(db, job)
        key = storage.new_key()
        np.savez_compressed(storage.path("processed", key, ".npz"), images=np.stack(arrays), image_ids=np.array(ids))
        db.add(PreprocessingRun(owner_id=job.owner_id, job_id=job.id, dataset_id=job.dataset_id,
                                config={**asdict(cfg), "preset": p["preset"], "layer": p["layer"]},
                                storage_key=key, n_images=len(arrays), image_ids=ids, warnings=warns[:200]))
        job.result = {"n_processed": len(arrays), "n_failed": len(failed), "failed": failed[:50]}
        job.status, job.finished_at, job.software_versions = "completed", _now(), versions()
        db.commit()
    except JobCancelled:
        _finish_cancelled(db, job_id)
    except Exception as exc:
        if key:
            storage.remove("processed", key, ".npz")
        _fail(db, job_id, exc, "preprocessing")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Pipeline jobs. Torch is imported lazily so the API runs without it; the two
# accessors below are the seams that tests replace.
# ---------------------------------------------------------------------------
class JobCancelled(Exception):
    pass


# Job kinds that check for a cancel request while running. The others are a single uninterruptible numeric
# call (feature extraction, clustering, sensitivity); they can only be cancelled while still queued.
CANCELLABLE_WHEN_RUNNING = frozenset({"preprocessing", "training", "validation"})


def get_train_fn():
    from diskwise_core.training import train_cae
    return train_cae


def cuda_available() -> bool:
    import torch
    return bool(torch.cuda.is_available())


def get_model_loader():
    """Returns (embed_fn(images)->(N,D), info dict) for a checkpoint path."""
    def load(path, device="cpu"):
        from diskwise_core.inference import extract_embeddings, load_model
        model, ck = load_model(path, device)
        info = {"latent_dim": ck["latent_dim"], "img_size": ck["img_size"], "n_parameters": model.n_parameters()}
        return (lambda imgs: extract_embeddings(model, imgs, device=device)), info
    return load


def get_reconstruction_scorer():
    """Returns load(path, device) -> score(images) -> per-image reconstruction MSE. A seam so tests need no torch."""
    def load(path, device="cpu"):
        from diskwise_core.inference import load_model, reconstruction_errors
        model, _ = load_model(path, device)
        return lambda imgs: reconstruction_errors(model, imgs, device=device)
    return load


def get_reconstructor():
    """Returns load(path, device) -> reconstruct(images) -> (N,H,W) decoder output. A seam so tests need no torch."""
    def load(path, device="cpu"):
        from diskwise_core.inference import load_model, reconstruct
        model, _ = load_model(path, device)
        return lambda imgs: reconstruct(model, imgs, device=device)
    return load


def _owned(db, model, record_id, owner_id, label):
    """Return a record only when it belongs to the worker job's owner."""
    if owner_id is None:
        raise ValueError("Worker job has no owner.")

    if record_id is None:
        raise ValueError(f"{label} reference is missing.")

    record = (
        db.query(model)
        .filter(
            model.id == record_id,
            model.owner_id == owner_id,
        )
        .one_or_none()
    )

    if record is None:
        raise ValueError(f"{label} not found or not owned by this job.")

    return record


def _owned_images(db, image_ids, owner_id, dataset_id, expected_ids=None):
    """Validate image IDs against the owner, dataset and preprocessing manifest."""
    if owner_id is None or dataset_id is None:
        raise ValueError("Image ownership context is incomplete.")

    ids = [int(image_id) for image_id in image_ids]

    if not ids:
        raise ValueError("Preprocessing bundle contains no image references.")

    if len(ids) != len(set(ids)):
        raise ValueError("Preprocessing bundle contains duplicate image references.")

    if expected_ids is not None:
        expected = [int(image_id) for image_id in expected_ids]
        if ids != expected:
            raise ValueError("Preprocessing bundle image references do not match its database manifest.")

    records = (
        db.query(Image)
        .filter(
            Image.id.in_(ids),
            Image.owner_id == owner_id,
            Image.dataset_id == dataset_id,
        )
        .all()
    )

    if len(records) != len(ids):
        raise ValueError("One or more preprocessing images are missing or not owned by this job.")

    return {record.id: record for record in records}


def _begin(db, job_id, expected_kind):
    """Load and validate the worker job before processing its inputs."""
    job = db.get(Job, job_id)

    if job is None:
        return None

    if job.status in ("cancelled", "cancelling"):
        if job.status == "cancelling":
            job.status, job.finished_at = "cancelled", _now()
            db.commit()
        return None

    if job.owner_id is None:
        raise ValueError("Worker job has no owner.")

    if job.kind != expected_kind:
        raise ValueError("Worker job type does not match the requested worker.")

    job.status, job.started_at = "running", _now()
    db.commit()
    return job


def _fail(db, job_id, exc, expected_kind):
    """Fail only the job type that this worker was authorized to execute."""
    db.rollback()
    job = db.get(Job, job_id)

    if job is None:
        return

    if job.kind != expected_kind:
        return

    job.status, job.error, job.finished_at = "failed", scrub_error(exc), _now()
    job.software_versions = versions()
    db.commit()


def _check_cancel(db, job) -> None:
    """Cooperative cancellation point: raises JobCancelled when the user asked to stop this job."""
    db.refresh(job)
    if job.status == "cancelling":
        raise JobCancelled()


def _finish_cancelled(db, job_id) -> None:
    db.rollback()
    job = db.get(Job, job_id)
    if job is not None:
        job.status, job.finished_at = "cancelled", _now()
        db.commit()


@limited
def run_training(session_factory, storage: Storage, job_id: int) -> None:
    from dataclasses import asdict

    from diskwise_core import splits
    from ..models import ModelVersion
    db = session_factory()
    key = None
    try:
        job = _begin(db, job_id, "training")
        if job is None:
            return
        p = job.params

        run = _owned(
            db, PreprocessingRun, p["preprocessing_run_id"],
            job.owner_id, "Preprocessing run"
        )
        if run.dataset_id != job.dataset_id:
            raise ValueError("Preprocessing run does not belong to this training job's dataset.")

        preprocessing_job = _owned(
            db, Job, run.job_id, job.owner_id, "Preprocessing job"
        )
        if preprocessing_job.kind != "preprocessing":
            raise ValueError("Preprocessing run has an invalid parent job.")

        z = np.load(storage.path("processed", run.storage_key, ".npz"))
        images, ids = z["images"], [int(i) for i in z["image_ids"]]

        if len(images) != len(ids):
            raise ValueError("Preprocessing image data and image references have different lengths.")

        image_records = _owned_images(
            db, ids, job.owner_id, run.dataset_id, run.image_ids
        )
        size = images.shape[-1]
        notes = []
        val = None
        if p["val_fraction"] > 0:
            names = {image_id: record.original_filename for image_id, record in image_records.items()}
            # Never silently train on the full dataset when the requested
            # group-aware holdout cannot be constructed. That would make a
            # configured validation run appear more rigorous than it is.
            tr, te = splits.group_split([names[i] for i in ids], p["val_fraction"], seed=p["seed"],
                                        pattern=p.get("group_pattern") or splits.DEFAULT_PATTERN)
            images, val = images[tr], images[te]
        key = storage.new_key()                                   # new file every time; never overwrites
        out = storage.path("models", key, ".pt")
        from diskwise_core.train_config import TrainConfig
        cfg = TrainConfig(epochs=p["epochs"], batch_size=p["batch_size"], lr=p["lr"], weight_decay=p["weight_decay"],
                          latent_dim=p["latent_dim"], img_size=size, seed=p["seed"], device=p["device"])

        def on_epoch(ep, tr_loss, va_loss):
            db.refresh(job)
            if job.status == "cancelling":
                raise JobCancelled()
            job.progress = ep / cfg.epochs
            db.commit()

        summary = get_train_fn()(images, out, cfg, val_images=val, overwrite=False, on_epoch=on_epoch)
        _check_cancel(db, job)                 # a cancel pressed during the final epoch must not be ignored
        db.add(ModelVersion(owner_id=job.owner_id, name=p["model_name"], storage_key=key, latent_dim=cfg.latent_dim, img_size=size,
                            n_parameters=summary["n_parameters"], training_job_id=job.id, dataset_id=run.dataset_id,
                            preprocessing_run_id=run.id, training_config=asdict(cfg),
                            training_summary={k: summary[k] for k in summary if k != "config"} | {"notes": notes,
                                              "n_train": int(len(images)), "n_val": 0 if val is None else int(len(val))}))
        job.status, job.finished_at, job.progress = "completed", _now(), 1.0
        job.result = {"best_monitored_loss": summary["best_monitored_loss"], "device": summary["device"], "notes": notes}
        job.software_versions = versions()
        db.commit()
    except JobCancelled:
        db.rollback()
        if key:
            storage.remove("models", key, ".pt"); storage.remove("models", key, ".json")
        _finish_cancelled(db, job_id)
    except Exception as exc:
        if key:
            storage.remove("models", key, ".pt"); storage.remove("models", key, ".json")
        _fail(db, job_id, exc, "training")
    finally:
        db.close()


@limited
def run_feature_extraction(session_factory, storage: Storage, job_id: int) -> None:
    from ..models import FeatureExtraction, ModelVersion
    db = session_factory()
    try:
        job = _begin(db, job_id, "feature_extraction")
        if job is None:
            return
        run = _owned(
            db, PreprocessingRun, job.params["preprocessing_run_id"],
            job.owner_id, "Preprocessing run"
        )
        mv = _owned(
            db, ModelVersion, job.params["model_version_id"],
            job.owner_id, "Model"
        )

        if run.dataset_id != job.dataset_id:
            raise ValueError("Preprocessing run does not belong to this feature-extraction job's dataset.")

        preprocessing_job = _owned(
            db, Job, run.job_id, job.owner_id, "Preprocessing job"
        )
        if preprocessing_job.kind != "preprocessing":
            raise ValueError("Preprocessing run has an invalid parent job.")

        if mv.training_job_id is not None:
            training_job = _owned(
                db, Job, mv.training_job_id, job.owner_id, "Model training job"
            )
            if training_job.kind != "training":
                raise ValueError("Model has an invalid training job.")

        if mv.preprocessing_run_id is not None:
            training_run = _owned(
                db, PreprocessingRun, mv.preprocessing_run_id,
                job.owner_id, "Model training preprocessing run"
            )
            if mv.dataset_id is not None and training_run.dataset_id != mv.dataset_id:
                raise ValueError("Model training dataset does not match its training preprocessing run.")

        if run.config["target_size"] != mv.img_size:
            raise ValueError(f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}.")

        z = np.load(storage.path("processed", run.storage_key, ".npz"))
        ids = [int(i) for i in z["image_ids"]]

        if len(z["images"]) != len(ids):
            raise ValueError("Preprocessing image data and image references have different lengths.")

        _owned_images(db, ids, job.owner_id, run.dataset_id, run.image_ids)

        embed, _ = get_model_loader()(storage.path("models", mv.storage_key, ".pt"))
        feats = np.asarray(embed(z["images"]), dtype=np.float32)
        if feats.shape != (len(z["images"]), mv.latent_dim) or not np.isfinite(feats).all():
            raise ValueError(f"Unexpected feature matrix {feats.shape} (expected latent dim {mv.latent_dim}, finite values).")
        key = storage.new_key()
        np.savez_compressed(storage.path("processed", key, ".npz"), features=feats, image_ids=np.asarray(ids))
        db.add(FeatureExtraction(owner_id=job.owner_id, job_id=job.id, preprocessing_run_id=run.id, model_version_id=mv.id, storage_key=key,
                                 n_images=len(feats), latent_dim=feats.shape[1], image_ids=ids))
        job.status, job.finished_at, job.progress = "completed", _now(), 1.0
        job.result = {"n_images": len(feats), "latent_dim": int(feats.shape[1])}
        job.software_versions = versions()
        db.commit()
    except Exception as exc:
        _fail(db, job_id, exc, "feature_extraction")
    finally:
        db.close()


@limited
def run_clustering_job(session_factory, storage: Storage, job_id: int) -> None:
    from collections import Counter

    from diskwise_core import clustering
    from ..models import (
        Cluster, ClusterAssignment, ClusteringRun,
        FeatureExtraction, ModelVersion,
    )
    db = session_factory()
    artifact_key = None
    try:
        job = _begin(db, job_id, "clustering")
        if job is None:
            return
        p = dict(job.params)
        fe = _owned(
            db, FeatureExtraction, p.pop("feature_extraction_id"),
            job.owner_id, "Feature extraction"
        )
        run_stability = p.pop("run_stability")

        run = _owned(
            db, PreprocessingRun, fe.preprocessing_run_id,
            job.owner_id, "Feature extraction preprocessing run"
        )
        if run.dataset_id != job.dataset_id:
            raise ValueError("Feature extraction does not belong to this clustering job's dataset.")

        feature_job = _owned(
            db, Job, fe.job_id, job.owner_id, "Feature extraction job"
        )
        if feature_job.kind != "feature_extraction":
            raise ValueError("Feature extraction has an invalid parent job.")

        model = _owned(
            db, ModelVersion, fe.model_version_id, job.owner_id, "Model"
        )

        if model.training_job_id is not None:
            training_job = _owned(
                db, Job, model.training_job_id, job.owner_id, "Model training job"
            )
            if training_job.kind != "training":
                raise ValueError("Model has an invalid training job.")

        if model.preprocessing_run_id is not None:
            model_training_run = _owned(
                db, PreprocessingRun, model.preprocessing_run_id,
                job.owner_id, "Model training preprocessing run"
            )
            if model.dataset_id is not None and model_training_run.dataset_id != model.dataset_id:
                raise ValueError("Model training dataset does not match its preprocessing run.")

        z = np.load(storage.path("processed", fe.storage_key, ".npz"))
        feats, ids = z["features"], [int(i) for i in z["image_ids"]]

        if len(feats) != len(ids):
            raise ValueError("Feature data and image references have different lengths.")

        _owned_images(db, ids, job.owner_id, run.dataset_id, fe.image_ids)
        if len(feats) < 10:
            raise ValueError("At least 10 images are required for clustering.")
        cfg = clustering.ClusterConfig(**p)
        out = clustering.run_clustering(feats, cfg)
        stability = clustering.clustering_stability(feats, cfg) if run_stability else None
        emb, labels, probs = out["embedding"], out["labels"], out["probabilities"]
        # Persist only server-generated fitted transforms for later, consistent inference.
        # This pickle is private, generated by this process, and never accepted from clients.
        import pickle
        artifact_key = storage.new_key()
        with open(storage.path("models", artifact_key, ".pkl"), "wb") as artifact_file:
            pickle.dump({"pca": out["models"]["pca"], "umap": out["models"]["umap"],
                         "hdbscan": out["models"]["hdbscan"], "config": out["config"]}, artifact_file, protocol=pickle.HIGHEST_PROTOCOL)
        cr = ClusteringRun(owner_id=job.owner_id, job_id=job.id, feature_extraction_id=fe.id, config=out["config"], metrics=out["metrics"],
                           stability=stability, pca_explained_variance=[float(v) for v in out["pca_explained_variance"]])
        sizes = Counter(int(l) for l in labels)
        cr.clusters = [Cluster(owner_id=job.owner_id, label=l, size=n) for l, n in sorted(sizes.items())]
        cr.assignments = [ClusterAssignment(owner_id=job.owner_id, image_id=ids[i], label=int(labels[i]), probability=float(probs[i]),
                                            umap_x=float(emb[i, 0]), umap_y=float(emb[i, 1]),
                                            umap_z=float(emb[i, 2]) if emb.shape[1] > 2 else None)
                          for i in range(len(ids))]
        db.add(cr)
        job.status, job.finished_at, job.progress = "completed", _now(), 1.0
        job.result = {"n_clusters": out["metrics"]["n_clusters"], "n_noise": out["metrics"]["n_noise"],
                      "pipeline_artifact_key": artifact_key, "inference_ready": True}
        job.software_versions = versions() | {"umap-learn": md.version("umap-learn"), "hdbscan": md.version("hdbscan"),
                                                "scikit-learn": md.version("scikit-learn")}
        db.commit()
    except Exception as exc:
        if artifact_key:
            storage.remove("models", artifact_key, ".pkl")
        _fail(db, job_id, exc, "clustering")
    finally:
        db.close()


@limited
def run_validation(session_factory, storage: Storage, job_id: int) -> None:
    from scipy.ndimage import zoom

    from diskwise_core import validation
    from ..models import ModelVersion, ValidationRun
    db = session_factory()
    try:
        job = _begin(db, job_id, "validation")
        if job is None:
            return
        p = job.params
        run = _owned(
            db, PreprocessingRun, p["preprocessing_run_id"],
            job.owner_id, "Preprocessing run"
        )
        mv = _owned(
            db, ModelVersion, p["model_version_id"],
            job.owner_id, "Model"
        )

        if run.dataset_id != job.dataset_id:
            raise ValueError("Preprocessing run does not belong to this validation job's dataset.")

        preprocessing_job = _owned(
            db, Job, run.job_id, job.owner_id, "Preprocessing job"
        )
        if preprocessing_job.kind != "preprocessing":
            raise ValueError("Preprocessing run has an invalid parent job.")

        if mv.training_job_id is not None:
            training_job = _owned(
                db, Job, mv.training_job_id, job.owner_id, "Model training job"
            )
            if training_job.kind != "training":
                raise ValueError("Model has an invalid training job.")

        if mv.preprocessing_run_id is not None:
            model_training_run = _owned(
                db, PreprocessingRun, mv.preprocessing_run_id,
                job.owner_id, "Model training preprocessing run"
            )
            if mv.dataset_id is not None and model_training_run.dataset_id != mv.dataset_id:
                raise ValueError("Model training dataset does not match its preprocessing run.")

        if run.config["target_size"] != mv.img_size:
            raise ValueError(f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}.")
        z = np.load(storage.path("processed", run.storage_key, ".npz"))
        validation_ids = [int(i) for i in z["image_ids"]]

        if len(z["images"]) != len(validation_ids):
            raise ValueError("Preprocessing image data and image references have different lengths.")

        _owned_images(db, validation_ids, job.owner_id, run.dataset_id, run.image_ids)

        rng = np.random.default_rng(p["seed"])
        idx = np.sort(rng.choice(len(z["images"]), size=min(p["max_images"], len(z["images"])), replace=False))
        imgs = z["images"][idx].astype(np.float32)
        if len(imgs) < 3:
            raise ValueError("Need at least 3 images.")
        embed, _ = get_model_loader()(storage.path("models", mv.storage_key, ".pt"))

        # Context for every number: how similar are embeddings of *different* images?
        e = np.asarray(embed(imgs))
        en = e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-12)
        sim = en @ en.T
        baseline = float(sim[~np.eye(len(e), dtype=bool)].mean())
        n_exp = len(p["experiments"])
        for k, kind in enumerate(p["experiments"], 1):
            _check_cancel(db, job)
            if kind == "rotation":
                res = validation.rotation_consistency(embed, imgs)
                params = {"angles": [30, 90, 180, 270]}
            elif kind == "noise":
                params = {"sigmas": [0.01, 0.05]}
                res = {str(s): validation.perturbation_consistency(
                    embed, imgs, lambda im, r, s=s: np.clip(im + r.normal(0, s, im.shape), 0, 1).astype(np.float32), p["seed"]) for s in params["sigmas"]}
            elif kind == "brightness":
                params = {"factors": [0.8, 1.2]}
                res = {str(f): validation.perturbation_consistency(embed, imgs, lambda im, r, f=f: np.clip(im * f, 0, 1), p["seed"]) for f in params["factors"]}
            else:  # resolution: degrade by 2x then restore the grid
                params = {"downsample_factor": 2}
                res = validation.perturbation_consistency(
                    embed, imgs, lambda im, r: zoom(zoom(im, 0.5, order=1), 2.0, order=1)[:im.shape[0], :im.shape[1]].astype(np.float32), p["seed"])
            db.add(ValidationRun(owner_id=job.owner_id, job_id=job.id, model_version_id=mv.id, preprocessing_run_id=run.id, kind=kind, params=params,
                                 results={"consistency": res, "baseline_between_images_mean_cosine": baseline, "n_images": int(len(imgs)),
                                          "note": "Cosine similarity of embeddings before/after perturbation. Interpret relative to the "
                                                  "between-image baseline: if the baseline is also near 1, high consistency is uninformative."}))
            job.progress = k / n_exp
            db.commit()
        job.status, job.finished_at = "completed", _now()
        job.result = {"experiments": p["experiments"], "baseline_between_images_mean_cosine": baseline}
        job.software_versions = versions()
        db.commit()
    except JobCancelled:
        _finish_cancelled(db, job_id)
    except Exception as exc:
        _fail(db, job_id, exc, "validation")
    finally:
        db.close()


@limited
def run_sensitivity(session_factory, storage: Storage, job_id: int) -> None:
    from diskwise_core import clustering
    from ..models import FeatureExtraction, ModelVersion
    db = session_factory()
    try:
        job = _begin(db, job_id, "sensitivity")
        if job is None:
            return
        p = job.params
        fe = _owned(
            db, FeatureExtraction, p["feature_extraction_id"],
            job.owner_id, "Feature extraction"
        )
        run = _owned(
            db, PreprocessingRun, fe.preprocessing_run_id,
            job.owner_id, "Feature extraction preprocessing run"
        )

        if run.dataset_id != job.dataset_id:
            raise ValueError("Feature extraction does not belong to this sensitivity job's dataset.")

        feature_job = _owned(
            db, Job, fe.job_id, job.owner_id, "Feature extraction job"
        )
        if feature_job.kind != "feature_extraction":
            raise ValueError("Feature extraction has an invalid parent job.")

        model = _owned(
            db, ModelVersion, fe.model_version_id, job.owner_id, "Model"
        )
        if model.training_job_id is not None:
            training_job = _owned(
                db, Job, model.training_job_id, job.owner_id, "Model training job"
            )
            if training_job.kind != "training":
                raise ValueError("Model has an invalid training job.")

        z = np.load(storage.path("processed", fe.storage_key, ".npz"))
        ids = [int(i) for i in z["image_ids"]]

        if len(z["features"]) != len(ids):
            raise ValueError("Feature data and image references have different lengths.")

        _owned_images(db, ids, job.owner_id, run.dataset_id, fe.image_ids)

        res = clustering.hdbscan_sweep(z["features"], clustering.ClusterConfig(seed=p["seed"]), p["min_cluster_sizes"], p["min_samples"])
        job.result = res
        job.status, job.finished_at, job.progress = "completed", _now(), 1.0
        job.software_versions = versions()
        db.commit()
    except Exception as exc:
        _fail(db, job_id, exc, "sensitivity")
    finally:
        db.close()


@limited
def run_heldout_evaluation(session_factory, storage: Storage, job_id: int) -> None:
    """Reconstruction error on a dataset the model was not trained on, next to the same measure on the model's own
    training data. Also reports how many held-out images are byte-identical to training images (leakage)."""
    from sqlalchemy import select

    from diskwise_core import validation
    from ..models import ModelVersion, ValidationRun
    db = session_factory()
    try:
        job = _begin(db, job_id, "heldout")
        if job is None:
            return
        p = job.params
        test_run = _owned(
            db, PreprocessingRun, p["preprocessing_run_id"],
            job.owner_id, "Held-out preprocessing run"
        )
        mv = _owned(
            db, ModelVersion, p["model_version_id"],
            job.owner_id, "Model"
        )

        if test_run.dataset_id != job.dataset_id:
            raise ValueError("Held-out preprocessing run does not belong to this job's dataset.")

        train_run = (
            _owned(
                db, PreprocessingRun, mv.preprocessing_run_id,
                job.owner_id, "Model training preprocessing run"
            )
            if mv.preprocessing_run_id else None
        )
        if train_run is None:
            raise ValueError("The model's training preprocessing run no longer exists, so a training-data baseline cannot be computed.")
        if train_run.dataset_id != mv.dataset_id:
            raise ValueError("Model training preprocessing run does not match the model's training dataset.")

        if test_run.dataset_id == train_run.dataset_id:
            raise ValueError("Held-out evaluation requires a dataset different from the model's training dataset.")

        test_parent = _owned(
            db, Job, test_run.job_id, job.owner_id, "Held-out preprocessing job"
        )
        if test_parent.kind != "preprocessing":
            raise ValueError("Held-out preprocessing run has an invalid parent job.")

        train_parent = _owned(
            db, Job, train_run.job_id, job.owner_id, "Training preprocessing job"
        )
        if train_parent.kind != "preprocessing":
            raise ValueError("Training preprocessing run has an invalid parent job.")

        if mv.training_job_id is not None:
            training_job = _owned(
                db, Job, mv.training_job_id, job.owner_id, "Model training job"
            )
            if training_job.kind != "training":
                raise ValueError("Model has an invalid training job.")

        for r in (test_run, train_run):
            if r.config["target_size"] != mv.img_size:
                raise ValueError(f"Image size mismatch: preprocessing {r.config['target_size']} vs model {mv.img_size}.")
        rng = np.random.default_rng(p["seed"])

        def sample(run):
            z = np.load(storage.path("processed", run.storage_key, ".npz"))
            ids = [int(i) for i in z["image_ids"]]

            if len(z["images"]) != len(ids):
                raise ValueError("Preprocessing image data and image references have different lengths.")

            _owned_images(db, ids, job.owner_id, run.dataset_id, run.image_ids)

            n = len(z["images"])
            idx = np.sort(rng.choice(n, size=min(p["max_images"], n), replace=False))
            return z["images"][idx].astype(np.float32), [ids[i] for i in idx]

        test_imgs, test_ids = sample(test_run)
        train_imgs, _ = sample(train_run)
        if len(test_imgs) < 3:
            raise ValueError("Need at least 3 held-out images.")
        score = get_reconstruction_scorer()(storage.path("models", mv.storage_key, ".pt"))
        _check_cancel(db, job)
        e_train = np.asarray(score(train_imgs))
        _check_cancel(db, job)
        e_test = np.asarray(score(test_imgs))
        train_hashes = set(db.scalars(
            select(Image.sha256).where(
                Image.owner_id == job.owner_id,
                Image.dataset_id == mv.dataset_id,
            )
        ))
        test_hashes = set(db.scalars(
            select(Image.sha256).where(
                Image.owner_id == job.owner_id,
                Image.dataset_id == test_run.dataset_id,
                Image.id.in_(test_ids),
            )
        ))
        summary = validation.heldout_summary(e_train, e_test)
        db.add(ValidationRun(
            owner_id=job.owner_id, job_id=job.id, model_version_id=mv.id, preprocessing_run_id=test_run.id, kind="heldout",
            params={"max_images": p["max_images"], "seed": p["seed"], "heldout_dataset_id": test_run.dataset_id, "training_dataset_id": mv.dataset_id},
            results={**summary, "training_preprocessing_run_id": train_run.id, "n_overlapping_with_training": len(test_hashes & train_hashes),
                     "note": "Mean squared reconstruction error per image. The training baseline is sampled from the model's own training run, "
                             "which can include images held out for validation. A ratio well above 1 means the model reconstructs unseen data "
                             "worse than its training data. This measures reconstruction fidelity, not scientific validity."}))
        job.status, job.finished_at, job.progress = "completed", _now(), 1.0
        job.result = {"mean_ratio": summary["mean_ratio"], "n_heldout": summary["heldout"]["n"]}
        job.software_versions = versions()
        db.commit()
    except JobCancelled:
        _finish_cancelled(db, job_id)
    except Exception as exc:
        _fail(db, job_id, exc, "heldout")
    finally:
        db.close()
