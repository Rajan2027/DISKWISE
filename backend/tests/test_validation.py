import pytest

from backend.app.workers import jobs as W
from backend.tests.test_pipeline import cluster, extract, fake_loader, fake_train, pipe, run_id, train  # noqa: F401


def checklist(c):
    return {i["key"]: i for i in c.get("/api/validation/checklist").json()}


def test_checklist_is_honest_before_any_work(pipe):
    cl = checklist(pipe)
    assert cl["rotation"]["status"] == "pending" and cl["real_data"]["status"] == "pending"
    assert cl["hdbscan_sensitivity"]["status"] == "pending" and cl["simulation_truth"]["status"] == "pending"
    assert not any(i["status"] == "completed" for i in cl.values())
    assert cl["independent_test"]["status"] == "pending"          # nothing has been evaluated on a separate dataset yet


def test_validation_run_results_and_checklist_update(pipe):
    train(pipe, val_fraction=0.25)
    r = pipe.post("/api/validation/run", json={"model_version_id": 1, "preprocessing_run_id": run_id(pipe), "max_images": 20})
    assert r.status_code == 202
    assert pipe.get(f"/api/jobs/{r.json()['id']}").json()["status"] == "completed"
    res = pipe.get("/api/validation/results").json()
    assert {v["kind"] for v in res} == {"rotation", "noise", "brightness", "resolution"}
    rot = next(v for v in res if v["kind"] == "rotation")["results"]
    assert -1 <= rot["baseline_between_images_mean_cosine"] <= 1 and rot["n_images"] == 20 and "baseline" in rot["note"]
    assert set(rot["consistency"]["per_angle"]) == {"30", "90", "180", "270"}
    assert set(next(v for v in res if v["kind"] == "noise")["results"]["consistency"]) == {"0.01", "0.05"}
    cl = checklist(pipe)
    assert all(cl[k]["status"] == "completed" for k in ("rotation", "noise", "brightness", "resolution", "group_split"))
    assert cl["real_data"]["status"] == "pending" and cl["cluster_stability"]["status"] == "pending"
    assert pipe.get("/api/validation/results", params={"model_version_id": 99}).json() == []


def test_validation_single_experiment_and_errors(pipe):
    train(pipe)
    jid = pipe.post("/api/validation/run", json={"model_version_id": 1, "preprocessing_run_id": run_id(pipe), "experiments": ["rotation"]}).json()["id"]
    assert [v["kind"] for v in pipe.get("/api/validation/results").json()] == ["rotation"]
    assert pipe.post("/api/validation/run", json={"model_version_id": 1, "preprocessing_run_id": run_id(pipe), "experiments": ["bogus"]}).status_code == 422
    assert pipe.post("/api/validation/run", json={"model_version_id": 9, "preprocessing_run_id": run_id(pipe)}).status_code == 404
    assert pipe.post("/api/validation/run", json={"model_version_id": 1, "preprocessing_run_id": run_id(pipe), "max_images": 5}).status_code == 422


def test_real_data_requires_observed_source(pipe):
    from backend.app.models import Dataset
    with pipe.app.state.session_factory() as db:
        db.get(Dataset, pipe.ds).source = "observed"; db.commit()
    extract(pipe)
    assert checklist(pipe)["real_data"]["status"] == "pending"         # extraction alone is not an evaluation
    pipe.post("/api/clustering/run", json={"feature_extraction_id": 1})
    assert checklist(pipe)["real_data"]["status"] == "completed"


def test_clustering_run_list_and_stability_flag(pipe):
    from backend.tests.test_pipeline import cluster
    cluster(pipe, run_stability=True)
    runs = pipe.get("/api/clustering").json()
    assert len(runs) == 1 and runs[0]["n_clusters"] >= 2 and runs[0]["stability_ari_mean"] is not None
    assert checklist(pipe)["cluster_stability"]["status"] == "completed"


def test_sensitivity_sweep_updates_checklist(pipe):
    extract(pipe)
    assert checklist(pipe)["hdbscan_sensitivity"]["status"] == "pending"
    r = pipe.post("/api/validation/sensitivity", json={"feature_extraction_id": 1, "min_cluster_sizes": [3, 5]})
    assert r.status_code == 202
    job = pipe.get(f"/api/jobs/{r.json()['id']}").json()
    assert job["status"] == "completed" and len(job["result"]["rows"]) == 2 and "baseline" in job["result"]
    assert checklist(pipe)["hdbscan_sensitivity"]["status"] == "completed"
    assert pipe.post("/api/validation/sensitivity", json={"feature_extraction_id": 1, "min_cluster_sizes": [99]}).status_code == 422
    assert pipe.post("/api/validation/sensitivity", json={"feature_extraction_id": 9}).status_code == 404
    assert pipe.post(f"/api/jobs/{job['id']}/rerun").status_code == 202


def test_interrupted_jobs_are_failed_on_restart(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app.config import Settings
    from backend.app.main import create_app
    from backend.app.models import Job
    s = Settings(database_url=f"sqlite:///{tmp_path/'r.db'}", storage_dir=tmp_path / "s", cors_origins=(), auth_secret_key="test-secret-key-at-least-32-characters-long")
    a = create_app(s)
    with TestClient(a) as first:
        first.post("/api/auth/register", json={"email": "restart@example.org", "password": "correct-horse-battery-1"})
        user_id = first.get("/api/auth/me").json()["id"]
    with a.state.session_factory() as db:
        db.add_all([Job(kind="training", status="running", owner_id=user_id), Job(kind="clustering", status="completed", owner_id=user_id)]); db.commit()
    b = create_app(s)
    with TestClient(b) as c:
        c.post("/api/auth/login", json={"email": "restart@example.org", "password": "correct-horse-battery-1"})
        by_kind = {j["kind"]: j for j in c.get("/api/jobs").json()["items"]}
    assert by_kind["training"]["status"] == "failed" and "restart" in by_kind["training"]["error"]
    assert by_kind["clustering"]["status"] == "completed"


# ---- held-out (independent test dataset) evaluation ------------------------

def second_run(c, name, n=12, seed_offset=100, radii=(10, 20)):
    """Create another dataset and return its preprocessing run id."""
    from backend.app.models import PreprocessingRun
    from backend.tests.test_pipeline import ring_fits
    ds = c.post("/api/datasets", json={"name": name, "source": "synthetic"}).json()["id"]
    files = [("files", (f"{name}{i // 4}_{i:05d}_1250.fits", ring_fits(radii[0] if i % 2 == 0 else radii[1], seed_offset + i, CDELT2=-1e-6, BUNIT="Jy/beam")))
             for i in range(n)]
    for k in range(0, n, 5):
        assert all(r["status"] == "stored" for r in c.post(f"/api/datasets/{ds}/upload", files=files[k:k + 5]).json()["results"])
    pre = c.post("/api/preprocessing/run", json={"dataset_id": ds, "preset": "flux_preserving", "target_size": 32}).json()
    assert c.get(f"/api/jobs/{pre['id']}").json()["status"] == "completed"
    with c.app.state.session_factory() as db:
        return db.query(PreprocessingRun).filter_by(dataset_id=ds).one().id


@pytest.fixture
def scorer(monkeypatch):
    """Deterministic stand-in for the torch reconstruction scorer."""
    monkeypatch.setattr(W, "get_reconstruction_scorer",
                        lambda: (lambda path, device="cpu": (lambda imgs: ((imgs - imgs.mean(axis=(1, 2), keepdims=True)) ** 2).mean(axis=(1, 2)))))


def test_heldout_evaluation_records_result_and_completes_checklist(pipe, scorer):
    train(pipe)
    held = second_run(pipe, "held")
    r = pipe.post("/api/validation/heldout", json={"model_version_id": 1, "preprocessing_run_id": held, "max_images": 10})
    assert r.status_code == 202, r.text
    assert pipe.get(f"/api/jobs/{r.json()['id']}").json()["status"] == "completed"
    res = next(v for v in pipe.get("/api/validation/results").json() if v["kind"] == "heldout")["results"]
    assert res["heldout"]["n"] == 10 and res["train"]["n"] == 10 and res["mean_ratio"] > 0
    assert res["n_overlapping_with_training"] == 0 and "reconstruction" in res["note"]
    assert checklist(pipe)["independent_test"]["status"] == "completed"


def test_heldout_rejects_the_training_dataset_and_unknown_ids(pipe, scorer):
    train(pipe)
    same = pipe.post("/api/validation/heldout", json={"model_version_id": 1, "preprocessing_run_id": run_id(pipe)})
    assert same.status_code == 422 and "different dataset" in same.json()["detail"]
    assert pipe.post("/api/validation/heldout", json={"model_version_id": 9, "preprocessing_run_id": run_id(pipe)}).status_code == 404
    assert checklist(pipe)["independent_test"]["status"] == "pending"      # a rejected request records nothing


def test_heldout_reports_images_shared_with_the_training_dataset(pipe, scorer):
    train(pipe)
    copy = second_run(pipe, "copy", n=12, seed_offset=0, radii=(8, 24))     # same bytes as the first 12 training files
    jid = pipe.post("/api/validation/heldout", json={"model_version_id": 1, "preprocessing_run_id": copy, "max_images": 20}).json()["id"]
    assert pipe.get(f"/api/jobs/{jid}").json()["status"] == "completed"
    res = next(v for v in pipe.get("/api/validation/results").json() if v["kind"] == "heldout")["results"]
    assert res["n_overlapping_with_training"] == 12                          # leakage is reported, not hidden


# ---- comparison with known simulation properties (stored) ------------------------------------------------------

def test_external_comparison_is_stored_and_completes_the_checklist(pipe):
    jid = cluster(pipe)
    assert checklist(pipe)["simulation_truth"]["status"] == "pending"
    r = pipe.post("/api/validation/external", json={"clustering_job_id": jid})
    assert r.status_code == 200, r.text
    body = r.json()
    live = pipe.get(f"/api/clustering/{jid}/external").json()                       # the read-only endpoint gives the same scores
    assert body["ari"] == live["ari"] and body["nmi"] == live["nmi"] and body["n_reference_groups"] == live["n_reference_groups"]
    stored = next(v for v in pipe.get("/api/validation/results").json() if v["kind"] == "external")
    assert stored["params"] == {"clustering_job_id": jid, "pattern": r"^(planet\d+)_"} and stored["results"]["purity"] == body["purity"]
    job = pipe.get(f"/api/jobs/{body['job_id']}").json()
    assert job["kind"] == "external" and job["status"] == "completed" and job["result"]["ari"] == body["ari"]
    assert checklist(pipe)["simulation_truth"]["status"] == "completed"


def test_external_comparison_with_a_bad_pattern_or_unknown_run_records_nothing(pipe):
    jid = cluster(pipe)
    assert pipe.post("/api/validation/external", json={"clustering_job_id": jid, "pattern": "("}).status_code == 422
    assert pipe.post("/api/validation/external", json={"clustering_job_id": jid, "pattern": "no_capture_group"}).status_code == 422
    assert pipe.post("/api/validation/external", json={"clustering_job_id": 999}).status_code == 404
    assert not any(v["kind"] == "external" for v in pipe.get("/api/validation/results").json())
    assert checklist(pipe)["simulation_truth"]["status"] == "pending"


def test_external_comparison_keeps_the_pattern_it_was_run_with(pipe):
    jid = cluster(pipe)
    pipe.post("/api/validation/external", json={"clustering_job_id": jid, "pattern": r"^(planet\d)"})
    pipe.post("/api/validation/external", json={"clustering_job_id": jid})
    patterns = [v["params"]["pattern"] for v in pipe.get("/api/validation/results").json() if v["kind"] == "external"]
    assert sorted(patterns) == sorted([r"^(planet\d)", r"^(planet\d+)_"])


# ---- checklist rows say what is missing ---------------------------------------------------------------------------

def test_pending_rows_explain_how_to_complete_them(pipe):
    cl = checklist(pipe)
    assert "validation fraction above 0" in cl["group_split"]["detail"]
    assert "No dataset is marked 'observed'" in cl["real_data"]["detail"]
    pipe.post("/api/datasets", json={"name": "obs", "source": "observed"})
    detail = checklist(pipe)["real_data"]["detail"]
    assert "1 dataset(s) marked 'observed' have no clustering run yet" in detail
    assert checklist(pipe)["real_data"]["status"] == "pending"                       # a dataset alone is not evidence

