"""Read-only diagnostic views of a finished analysis (notebook sections 1.3, 4, 5, 7, 9, 11, 15).

Everything here is derived from stored artefacts of the *owner's* runs; nothing is recomputed with new
parameters and nothing about a cluster is interpreted. Torch is only needed by the reconstruction route
and is reached through a seam in `workers.jobs`.
"""
from __future__ import annotations

import hashlib
import io
import pickle

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from diskwise_core import morphology

from ..auth import get_current_user
from ..deps import get_db, get_storage
from ..models import AuditEvent, ClusterAssignment, ClusteringRun, FeatureExtraction, Image, Job, ModelVersion, PreprocessingRun
from ..workers import jobs as W
from .pipeline import _need, _run_for_job

router = APIRouter(tags=["insights"], dependencies=[Depends(get_current_user)])

FEATURES = ["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction", "radial_std", "asymmetry", "n_bright_regions"]
MAX_GRID = 36
MAX_RECON = 8


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return buf.getvalue()


def _mpl():
    import matplotlib
    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt
    return plt


def _processed(db, storage, run_id: int):
    run = _need(db, PreprocessingRun, run_id, "Preprocessing run")
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    return run, z["images"], [int(i) for i in z["image_ids"]]


def _names(db, ids):
    return {i.id: i.original_filename for i in db.scalars(select(Image).where(Image.id.in_(ids)))}


def _finite(v):
    return float(v) if v is not None and np.isfinite(v) else None


def _clustering_context(db, storage, job_id: int):
    cr = _run_for_job(db, job_id)
    fe = _need(db, FeatureExtraction, cr.feature_extraction_id, "Feature extraction")
    run = _need(db, PreprocessingRun, fe.preprocessing_run_id, "Preprocessing run")
    return cr, fe, run


# ---- UMAP coloured by a measurement, per-cluster histograms, flux columns (notebook §9, §11) -------------------
@router.get("/api/clustering/{job_id}/measurements")
def measurements(job_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """One row per clustered image: UMAP position, label, membership probability and the eight legacy
    measurements, computed on the *preprocessed* images the model saw (normalised units, not physical)."""
    cr, _, run = _clustering_context(db, storage, job_id)
    z = np.load(storage.path("processed", run.storage_key, ".npz"))
    pos = {int(i): k for k, i in enumerate(z["image_ids"])}
    rows = db.scalars(select(ClusterAssignment).where(
        ClusterAssignment.clustering_run_id == cr.id, ClusterAssignment.owner_id == db.info.get("owner_id"))
        .order_by(ClusterAssignment.image_id)).all()
    rows = [a for a in rows if a.image_id in pos]
    if not rows:
        raise HTTPException(409, "No preprocessed images are available for this run")
    names = _names(db, [a.image_id for a in rows])
    feats = {k: [] for k in FEATURES}
    for a in rows:
        f = morphology.compute_legacy_features(z["images"][pos[a.image_id]])
        for k in FEATURES:
            feats[k].append(_finite(f.get(k)))
    return {"job_id": job_id, "n": len(rows), "image_ids": [a.image_id for a in rows], "filenames": [names.get(a.image_id) for a in rows],
            "labels": [a.label for a in rows], "probabilities": [a.probability for a in rows],
            "umap": [[a.umap_x, a.umap_y] + ([a.umap_z] if a.umap_z is not None else []) for a in rows],
            "features": feats, "units_note": morphology.LEGACY_UNITS_NOTE,
            "note": "Descriptive measurements of preprocessed images. They are proxies, not detections of rings, gaps or planets."}


# ---- HDBSCAN condensed tree (notebook §9) ------------------------------------------------------------------
def condensed_tree_layout(tree: np.ndarray, selected: set[int], n_points: int) -> dict:
    """Cluster-level layout of an HDBSCAN condensed tree (structured array: parent, child, lambda_val, child_size)."""
    parent, child, lam, size = (np.asarray(tree[k]) for k in ("parent", "child", "lambda_val", "child_size"))
    if len(parent) == 0:
        return {"nodes": [], "root": None}
    root = int(parent.min())
    is_cluster_child = size > 1
    members = {int(root)} | {int(c) for c in child[is_cluster_child]}
    kids: dict[int, list[int]] = {m: [] for m in members}
    birth, count = {root: 0.0}, {root: int(n_points)}
    for p, c, l, s in zip(parent, child, lam, size):
        if s > 1:
            kids[int(p)].append(int(c)); birth[int(c)] = float(l); count[int(c)] = int(s)
    death = {m: float(lam[parent == m].max()) if (parent == m).any() else birth[m] for m in members}
    x, nxt = {}, [0]

    def place(n):
        if not kids[n]:
            x[n] = float(nxt[0]); nxt[0] += 1
        else:
            for k in kids[n]:
                place(k)
            x[n] = float(np.mean([x[k] for k in kids[n]]))
    import sys
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000))
    place(root)
    return {"root": root, "nodes": [{"id": m, "parent": next((p for p, ks in kids.items() if m in ks), None), "x": x[m], "size": count[m],
                                     "lambda_birth": birth[m], "lambda_death": death[m], "selected": m in selected,
                                     "children": kids[m]} for m in sorted(members)]}


@router.get("/api/clustering/{job_id}/condensed-tree")
def condensed_tree(job_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    job = _need(db, Job, job_id, "Clustering job")
    key = (job.result or {}).get("pipeline_artifact_key")
    if not key:
        raise HTTPException(409, "This run has no saved clustering state; re-run clustering.")
    cr = _run_for_job(db, job_id)
    try:
        with open(storage.path("models", key, ".pkl"), "rb") as f:        # server-generated artefact (see SCIENTIFIC_METHODOLOGY.md)
            fitted = pickle.load(f)
        tree = fitted["hdbscan"].condensed_tree_
        raw = tree._raw_tree
        try:
            selected = {int(c) for c in tree._select_clusters()}
        except Exception:
            selected = set()
    except Exception as exc:
        raise HTTPException(500, "Saved clustering state could not be read; re-run clustering.") from exc
    n_points = int(sum(c.size for c in cr.clusters))
    out = condensed_tree_layout(raw, selected, n_points)
    return {**out, "n_points": n_points, "lambda_note": "lambda = 1 / distance in the clustered space; larger = denser. Selected clusters are those HDBSCAN (EOM) kept."}


# ---- dataset-level pixel statistics and random sample grid (notebook §1.3) ---------------------------------
@router.get("/api/preprocessing-runs/{run_id}/pixel-statistics")
def pixel_statistics(run_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    run, images, ids = _processed(db, storage, run_id)
    flat = images.reshape(len(images), -1).astype(np.float64)
    names = _names(db, ids)
    mean, std, peak = flat.mean(axis=1), flat.std(axis=1), flat.max(axis=1)
    return {"preprocessing_run_id": run.id, "n": len(ids), "image_ids": ids, "filenames": [names.get(i) for i in ids],
            "mean": mean.tolist(), "std": std.tolist(), "peak": peak.tolist(),
            "summary": {k: {"mean": float(v.mean()), "std": float(v.std()), "min": float(v.min()), "max": float(v.max())}
                        for k, v in (("mean", mean), ("std", std), ("peak", peak))},
            "config": run.config, "note": "Statistics of preprocessed (per-image normalised) pixels, not physical flux."}


@router.get("/api/preprocessing-runs/{run_id}/sample-grid")
def sample_grid(run_id: int, n: int = Query(16, ge=1, le=MAX_GRID), seed: int = Query(0, ge=0, le=2**31 - 1),
                cmap: str = Query("inferno"), db: Session = Depends(get_db), storage=Depends(get_storage)):
    from ..services.preview import CMAPS
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    run, images, ids = _processed(db, storage, run_id)
    idx = np.sort(np.random.default_rng(seed).choice(len(images), size=min(n, len(images)), replace=False))
    names = _names(db, [ids[i] for i in idx])
    plt = _mpl()
    cols = min(4, len(idx)); rows = int(np.ceil(len(idx) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3 * cols, 3 * rows), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for ax, i in zip(axes.flat, idx):
        ax.imshow(images[i], origin="lower", cmap=cmap, vmin=0, vmax=1)
        ax.set_title(str(names.get(ids[i], ids[i]))[:28], fontsize=7)
    return Response(_png(fig), media_type="image/png", headers={"X-Images": str(len(idx)), "Cache-Control": "private, max-age=300"})


# ---- input / reconstruction / residual (notebook §5) -------------------------------------------------------
@router.get("/api/models/{model_id}/reconstruction")
def reconstruction(model_id: int, preprocessing_run_id: int = Query(..., ge=1), n: int = Query(6, ge=1, le=MAX_RECON),
                   seed: int = Query(0, ge=0, le=2**31 - 1), db: Session = Depends(get_db), storage=Depends(get_storage)):
    mv = _need(db, ModelVersion, model_id, "Model")
    run, images, ids = _processed(db, storage, preprocessing_run_id)
    if run.config["target_size"] != mv.img_size:
        raise HTTPException(422, f"Image size mismatch: preprocessing {run.config['target_size']} vs model {mv.img_size}.")
    idx = np.sort(np.random.default_rng(seed).choice(len(images), size=min(n, len(images)), replace=False))
    try:
        recon = np.asarray(W.get_reconstructor()(storage.path("models", mv.storage_key, ".pt"))(images[idx].astype(np.float32)))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"Reconstruction failed: {W.scrub_error(exc, 300)}") from exc
    names = _names(db, [ids[i] for i in idx])
    plt = _mpl()
    fig, axes = plt.subplots(3, len(idx), figsize=(2.4 * len(idx), 7.2), squeeze=False)
    resid = np.abs(images[idx] - recon)
    for j, i in enumerate(idx):
        for r, (data, cm, label) in enumerate(((images[i], "inferno", "Input"), (recon[j], "inferno", "Reconstruction"), (resid[j], "hot", "Residual |ΔI|"))):
            ax = axes[r, j]; ax.imshow(data, origin="lower", cmap=cm, vmin=0, vmax=1); ax.set_xticks([]); ax.set_yticks([])
            if j == 0: ax.set_ylabel(label, fontsize=9)
            if r == 0: ax.set_title(str(names.get(ids[i], ids[i]))[:22], fontsize=7)
    return Response(_png(fig), media_type="image/png",
                    headers={"X-Mean-Residual": f"{float(resid.mean()):.6f}", "X-Images": str(len(idx)), "Cache-Control": "private, max-age=300"})


# ---- downloads (notebook §15) ------------------------------------------------------------------------------
def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def _safe_name(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in text)[:80] or "download"


@router.get("/api/models/{model_id}/checkpoint")
def download_checkpoint(model_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    mv = _need(db, ModelVersion, model_id, "Model")
    path = storage.path("models", mv.storage_key, ".pt")
    if not path.exists():
        raise HTTPException(404, "Checkpoint file is not available on this server")
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="model.checkpoint_downloaded", detail={"model_id": mv.id})); db.commit()
    return FileResponse(path, media_type="application/octet-stream", filename=f"{_safe_name(mv.name)}_v{mv.id}.pt",
                        headers={"X-Content-SHA256": _sha256(path), "Cache-Control": "private, no-store"})


@router.get("/api/clustering/{job_id}/state")
def download_clustering_state(job_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """The fitted PCA + UMAP + HDBSCAN objects. It is a Python pickle: only load a copy you downloaded from your own server."""
    job = _need(db, Job, job_id, "Clustering job")
    _run_for_job(db, job_id)
    key = (job.result or {}).get("pipeline_artifact_key")
    path = storage.path("models", key, ".pkl") if key else None
    if not path or not path.exists():
        raise HTTPException(404, "No saved clustering state for this run")
    db.add(AuditEvent(user_id=db.info.get("owner_id"), action="clustering.state_downloaded", detail={"job_id": job.id})); db.commit()
    return FileResponse(path, media_type="application/octet-stream", filename=f"clustering_state_job{job.id}.pkl",
                        headers={"X-Content-SHA256": _sha256(path), "X-Pickle-Warning": "load only files you generated yourself",
                                 "Cache-Control": "private, no-store"})
