import hashlib
import pickle

import numpy as np
import pytest

from backend.app.api.insights import FEATURES, condensed_tree_layout
from backend.app.workers import jobs as W

from .test_pipeline import cluster, pipe, run_id, train  # noqa: F401  (pipe is a fixture)


def fake_reconstructor(path, device="cpu"):
    return lambda imgs: np.clip(imgs * 0.9, 0, 1)


@pytest.fixture
def done(pipe):
    jid = cluster(pipe)
    assert pipe.get(f"/api/jobs/{jid}").json()["status"] == "completed"
    pipe.jid = jid
    return pipe


def other_user(c):
    r = c.post("/api/auth/register", json={"email": "someone.else@example.org", "password": "correct-horse-battery-2"})
    assert r.status_code == 201, r.text


# ---- measurements ------------------------------------------------------------------------------------------
def test_measurements_columns_align_and_are_finite_or_null(done):
    m = done.get(f"/api/clustering/{done.jid}/measurements").json()
    n = m["n"]
    assert n == 24 and len(m["labels"]) == len(m["umap"]) == len(m["probabilities"]) == len(m["filenames"]) == n
    assert set(m["features"]) == set(FEATURES) and all(len(v) == n for v in m["features"].values())
    assert all(0 <= p <= 1 for p in m["probabilities"]) and all(len(u) >= 2 for u in m["umap"])
    assert "not" in m["note"].lower() and m["units_note"].startswith("legacy")
    assert m["filenames"][0].startswith("planet")


def test_measurements_404_for_unknown_and_other_account(done):
    assert done.get("/api/clustering/999/measurements").status_code == 404
    other_user(done)
    assert done.get(f"/api/clustering/{done.jid}/measurements").status_code == 404


# ---- condensed tree ----------------------------------------------------------------------------------------
def test_condensed_tree_layout_unit():
    dt = np.dtype([("parent", "<i8"), ("child", "<i8"), ("lambda_val", "<f8"), ("child_size", "<i8")])
    tree = np.array([(10, 11, 0.5, 6), (10, 12, 0.5, 4),            # root splits into two clusters
                     (11, 0, 1.0, 1), (11, 1, 1.2, 1), (12, 2, 0.9, 1)], dtype=dt)
    out = condensed_tree_layout(tree, {11, 12}, 10)
    nodes = {n["id"]: n for n in out["nodes"]}
    assert out["root"] == 10 and set(nodes) == {10, 11, 12}
    assert nodes[10]["children"] == [11, 12] and nodes[11]["parent"] == 10
    assert nodes[10]["lambda_birth"] == 0.0 and nodes[11]["lambda_birth"] == 0.5 and nodes[11]["lambda_death"] == 1.2
    assert nodes[11]["x"] < nodes[12]["x"] and nodes[10]["x"] == pytest.approx((nodes[11]["x"] + nodes[12]["x"]) / 2)
    assert nodes[11]["selected"] and not nodes[10]["selected"] and nodes[10]["size"] == 10


def test_condensed_tree_endpoint(done):
    t = done.get(f"/api/clustering/{done.jid}/condensed-tree").json()
    assert t["root"] is not None and len(t["nodes"]) >= 1 and t["n_points"] == 24
    assert all(n["lambda_death"] >= n["lambda_birth"] for n in t["nodes"])
    other_user(done)
    assert done.get(f"/api/clustering/{done.jid}/condensed-tree").status_code == 404


# ---- pixel statistics and sample grid ----------------------------------------------------------------------
def test_pixel_statistics_and_grid(pipe):
    rid = run_id(pipe)
    s = pipe.get(f"/api/preprocessing-runs/{rid}/pixel-statistics").json()
    assert s["n"] == 24 and len(s["mean"]) == len(s["std"]) == len(s["peak"]) == 24
    assert 0 <= s["summary"]["peak"]["max"] <= 1.0000001
    g = pipe.get(f"/api/preprocessing-runs/{rid}/sample-grid", params={"n": 8, "seed": 3})
    assert g.status_code == 200 and g.content[:8] == b"\x89PNG\r\n\x1a\n" and g.headers["x-images"] == "8"
    assert pipe.get(f"/api/preprocessing-runs/{rid}/sample-grid", params={"n": 8, "seed": 3}).content == g.content   # seeded = repeatable
    assert pipe.get(f"/api/preprocessing-runs/{rid}/sample-grid", params={"n": 500}).status_code == 422
    assert pipe.get(f"/api/preprocessing-runs/{rid}/sample-grid", params={"cmap": "jet"}).status_code == 422
    assert pipe.get("/api/preprocessing-runs/999/pixel-statistics").status_code == 404
    other_user(pipe)
    assert pipe.get(f"/api/preprocessing-runs/{rid}/pixel-statistics").status_code == 404
    assert pipe.get(f"/api/preprocessing-runs/{rid}/sample-grid").status_code == 404


# ---- reconstruction ----------------------------------------------------------------------------------------
def test_reconstruction_png_and_errors(pipe, monkeypatch):
    monkeypatch.setattr(W, "get_reconstructor", lambda: fake_reconstructor)
    train(pipe)
    r = pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": run_id(pipe), "n": 4})
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG" and r.headers["x-images"] == "4"
    assert float(r.headers["x-mean-residual"]) > 0
    assert pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": run_id(pipe), "n": 50}).status_code == 422
    assert pipe.get("/api/models/9/reconstruction", params={"preprocessing_run_id": run_id(pipe)}).status_code == 404
    assert pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": 99}).status_code == 404


def test_reconstruction_size_mismatch_and_failure(pipe, monkeypatch):
    train(pipe)
    pre2 = pipe.post("/api/preprocessing/run", json={"dataset_id": pipe.ds, "preset": "flux_preserving", "target_size": 48}).json()
    from backend.app.models import PreprocessingRun
    with pipe.app.state.session_factory() as db:
        rid2 = db.query(PreprocessingRun).filter(PreprocessingRun.job_id == pre2["id"]).one().id
    assert pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": rid2}).status_code == 422
    def boom(path, device="cpu"):
        raise RuntimeError("bad weights at /srv/secret/path/models/x.pt")
    monkeypatch.setattr(W, "get_reconstructor", lambda: boom)
    r = pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": run_id(pipe)})
    assert r.status_code == 500 and "/srv/secret" not in r.text


def test_reconstruction_other_account(pipe, monkeypatch):
    monkeypatch.setattr(W, "get_reconstructor", lambda: fake_reconstructor)
    train(pipe); rid = run_id(pipe)
    other_user(pipe)
    assert pipe.get("/api/models/1/reconstruction", params={"preprocessing_run_id": rid}).status_code == 404


# ---- downloads ---------------------------------------------------------------------------------------------
def test_checkpoint_download_hash_and_audit(pipe):
    train(pipe)
    r = pipe.get("/api/models/1/checkpoint")
    assert r.status_code == 200 and r.content == b"fake-checkpoint"
    assert r.headers["x-content-sha256"] == hashlib.sha256(b"fake-checkpoint").hexdigest()
    assert 'filename="m1_v1.pt"' in r.headers["content-disposition"] and "no-store" in r.headers["cache-control"]
    from backend.app.models import AuditEvent
    with pipe.app.state.session_factory() as db:
        assert db.query(AuditEvent).filter(AuditEvent.action == "model.checkpoint_downloaded").count() == 1
    assert pipe.get("/api/models/9/checkpoint").status_code == 404


def test_clustering_state_download(done):
    r = done.get(f"/api/clustering/{done.jid}/state")
    assert r.status_code == 200 and r.headers["x-pickle-warning"]
    assert r.headers["x-content-sha256"] == hashlib.sha256(r.content).hexdigest()
    assert set(pickle.loads(r.content)) >= {"pca", "umap", "hdbscan", "config"}        # test data is our own server artefact
    assert done.get("/api/clustering/999/state").status_code == 404


def test_downloads_blocked_for_other_account(done):
    train(done)
    other_user(done)
    assert done.get("/api/models/1/checkpoint").status_code == 404
    assert done.get(f"/api/clustering/{done.jid}/state").status_code == 404


def test_notebook_preset_runs_through_the_api_and_records_the_pdf_order(pipe):
    r = pipe.post("/api/preprocessing/run", json={"dataset_id": pipe.ds, "preset": "notebook", "target_size": 32})
    assert r.status_code in (200, 202), r.text
    from backend.app.models import PreprocessingRun
    with pipe.app.state.session_factory() as db:
        run = db.query(PreprocessingRun).filter(PreprocessingRun.job_id == r.json()["id"]).one()
        assert run.config["order"] == "background_first" and run.config["target_size"] == 32
        assert run.n_images == 24
    assert pipe.post("/api/preprocessing/run", json={"dataset_id": pipe.ds, "preset": "typo", "target_size": 32}).status_code == 422
