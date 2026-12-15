"""Lifecycle tests for jobs, models and feature extractions."""
import glob
import os

import pytest

from backend.app.models import FeatureExtraction, Image, Job, ModelVersion, PreprocessingRun
from backend.app.workers import jobs as W
from backend.tests.conftest import client  # noqa: F401
from backend.tests.test_pipeline import cluster, extract, fake_loader, fake_train, pipe, run_id, train  # noqa: F401


def _make_job(pipe, kind="preprocessing", status="queued", **params):
    with pipe.app.state.session_factory() as db:
        job = Job(owner_id=db.query(Job).first().owner_id, kind=kind, status=status, dataset_id=pipe.ds,
                  params=params or {"preset": "flux_preserving", "target_size": 32, "layer": 0})
        db.add(job); db.commit()
        return job.id


def _status(pipe, jid):
    return pipe.get(f"/api/jobs/{jid}").json()["status"]


# ---------------------------------------------------------------- jobs
def test_queued_job_of_any_kind_can_be_cancelled_and_never_starts(pipe):
    jid = _make_job(pipe)
    assert pipe.post(f"/api/jobs/{jid}/cancel").json()["status"] == "cancelled"
    W.run_preprocessing(pipe.app.state.session_factory, pipe.app.state.storage, jid)   # the worker picks it up late
    assert _status(pipe, jid) == "cancelled"                                          # ...and must not resurrect it
    with pipe.app.state.session_factory() as db:
        assert db.query(PreprocessingRun).filter(PreprocessingRun.job_id == jid).count() == 0


def test_running_uninterruptible_job_cannot_be_cancelled(pipe):
    jid = _make_job(pipe, kind="clustering", status="running")
    r = pipe.post(f"/api/jobs/{jid}/cancel")
    assert r.status_code == 409 and "cannot be interrupted" in r.json()["detail"]


def test_finished_job_cannot_be_cancelled_and_unknown_job_404(pipe):
    jid = train(pipe)
    assert pipe.post(f"/api/jobs/{jid}/cancel").status_code == 409
    assert pipe.post("/api/jobs/99999/cancel").status_code == 404


def test_running_preprocessing_stops_at_next_image(pipe, monkeypatch):
    from diskwise_core import fits_io
    jid = _make_job(pipe)
    real, seen = fits_io.load_fits, []

    def load_then_cancel(*a, **kw):
        seen.append(1)
        if len(seen) == 2:                                   # the user presses Cancel during image 2
            assert pipe.post(f"/api/jobs/{jid}/cancel").json()["status"] == "cancelling"
        return real(*a, **kw)
    monkeypatch.setattr(fits_io, "load_fits", load_then_cancel)
    W.run_preprocessing(pipe.app.state.session_factory, pipe.app.state.storage, jid)
    assert _status(pipe, jid) == "cancelled" and len(seen) < 24
    with pipe.app.state.session_factory() as db:
        assert db.query(PreprocessingRun).filter(PreprocessingRun.job_id == jid).count() == 0


def test_cancel_pressed_during_final_epoch_still_wins(pipe, monkeypatch):
    def train_then_cancel(images, out_path, cfg, **kw):
        out = fake_train(images, out_path, cfg, **kw)
        with pipe.app.state.session_factory() as db:
            j = db.query(Job).filter(Job.kind == "training", Job.status == "running").one()
            j.status = "cancelling"; db.commit()
        return out
    monkeypatch.setattr(W, "get_train_fn", lambda: train_then_cancel)
    before = pipe.get("/api/models").json()["total"]
    jid = train(pipe)
    assert _status(pipe, jid) == "cancelled"
    assert pipe.get("/api/models").json()["total"] == before            # no model registered
    assert not glob.glob(str(pipe.storage_root / "models" / "*.pt"))     # the finished checkpoint was cleaned up


def test_worker_survives_job_deleted_while_running(pipe, monkeypatch):
    jid = _make_job(pipe)
    from diskwise_core import fits_io
    def boom(*a, **k):
        with pipe.app.state.session_factory() as db:
            db.delete(db.get(Job, jid)); db.commit()
        raise RuntimeError("x")
    monkeypatch.setattr(fits_io, "load_fits", boom)
    W.run_preprocessing(pipe.app.state.session_factory, pipe.app.state.storage, jid)   # must not raise


def test_training_cancel_endpoint_is_consistent_with_generic_cancel(pipe):
    jid = _make_job(pipe, kind="training")
    r = pipe.post(f"/api/training/{jid}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["finished_at"]


# ---------------------------------------------------------------- models
def test_training_prechecks_fail_fast(pipe, monkeypatch):
    monkeypatch.setattr(W, "cuda_available", lambda: False)
    r = pipe.post("/api/training/start", json={"preprocessing_run_id": run_id(pipe), "model_name": "g", "epochs": 1, "device": "cuda"})
    assert r.status_code == 422 and "CUDA" in r.json()["detail"]

    def no_torch():
        raise ImportError("No module named 'torch'")
    monkeypatch.setattr(W, "get_train_fn", no_torch)
    r = pipe.post("/api/training/start", json={"preprocessing_run_id": run_id(pipe), "model_name": "g", "epochs": 1})
    assert r.status_code == 503 and "PyTorch" in r.json()["detail"]


def test_model_rename_and_validation(pipe):
    train(pipe)
    mid = pipe.get("/api/models").json()["items"][0]["id"]
    assert pipe.patch(f"/api/models/{mid}", json={"name": "  disk-v2  "}).json()["name"] == "disk-v2"
    assert pipe.patch(f"/api/models/{mid}", json={"name": ""}).status_code == 422
    assert pipe.patch("/api/models/9999", json={"name": "x"}).status_code == 404


def test_model_delete_removes_checkpoint_and_respects_dependents(pipe):
    train(pipe)
    mid = pipe.get("/api/models").json()["items"][0]["id"]
    fe_job = extract(pipe)
    r = pipe.delete(f"/api/models/{mid}")
    assert r.status_code == 409 and "feature extraction" in r.json()["detail"]
    fe_id = next(f["id"] for f in pipe.get("/api/features").json() if f["job_id"] == fe_job)
    assert pipe.delete(f"/api/features/{fe_id}").status_code == 204
    pt_before, js_before = (len(glob.glob(str(pipe.storage_root / "models" / f"*{ext}"))) for ext in (".pt", ".json"))
    assert pipe.delete(f"/api/models/{mid}").status_code == 204
    assert len(glob.glob(str(pipe.storage_root / "models" / "*.pt"))) == pt_before - 1      # extract() trained a second model
    assert len(glob.glob(str(pipe.storage_root / "models" / "*.json"))) <= js_before
    assert pipe.get(f"/api/models/{mid}").status_code == 404


def test_models_are_private_to_their_owner(pipe):
    train(pipe)
    mid = pipe.get("/api/models").json()["items"][0]["id"]
    pipe.post("/api/auth/logout")
    pipe.post("/api/auth/register", json={"email": "other@example.org", "password": "correct-horse-battery-1"})
    assert pipe.delete(f"/api/models/{mid}").status_code == 404
    assert pipe.patch(f"/api/models/{mid}", json={"name": "x"}).status_code == 404


# ---------------------------------------------------------------- features
def test_feature_list_is_enriched_and_delete_cleans_everything(pipe):
    jid = extract(pipe)
    row = next(f for f in pipe.get("/api/features").json() if f["job_id"] == jid)
    assert row["model_name"] and row["dataset_id"] == pipe.ds and row["n_images"] == 24 and row["n_clustering_runs"] == 0
    npz_before = len(glob.glob(str(pipe.storage_root / "processed" / "*.npz")))
    assert pipe.delete(f"/api/features/{row['id']}").status_code == 204
    assert len(glob.glob(str(pipe.storage_root / "processed" / "*.npz"))) == npz_before - 1
    assert pipe.get(f"/api/jobs/{jid}").status_code == 404
    assert pipe.delete(f"/api/features/{row['id']}").status_code == 404


def test_feature_delete_blocked_by_clustering_runs(pipe):
    cluster(pipe)
    fe = pipe.get("/api/features").json()[0]
    assert fe["n_clustering_runs"] >= 1
    r = pipe.delete(f"/api/features/{fe['id']}")
    assert r.status_code == 409 and "clustering run" in r.json()["detail"]


def test_feature_summary_warns_about_collapsed_embeddings(pipe, monkeypatch):
    import numpy as np
    from backend.app.api import pipeline as P
    assert P._feature_warnings(np.zeros((30, 8)))
    assert any("constant" in w for w in P._feature_warnings(np.c_[np.zeros(30), np.random.rand(30, 3)]))
    assert any("Fewer than 10" in w for w in P._feature_warnings(np.random.rand(5, 3)))
    assert P._feature_warnings(np.random.rand(30, 4)) == []
    jid = extract(pipe)
    assert "warnings" in pipe.get(f"/api/features/{jid}").json()
