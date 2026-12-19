import io

import numpy as np
import pytest
from astropy.io import fits

from backend.app.workers import jobs as W


def ring_fits(radius, seed, **hdr):
    rng = np.random.default_rng(seed)
    y, x = np.indices((64, 64))
    img = np.exp(-0.5 * ((np.hypot(y - 31.5, x - 31.5) - radius) / 3) ** 2) + rng.normal(0, 0.01, (64, 64))
    h = fits.PrimaryHDU(img.astype(">f4"))
    for k, v in hdr.items():
        h.header[k] = v
    b = io.BytesIO(); h.writeto(b)
    return b.getvalue()


def fake_train(images, out_path, cfg, val_images=None, overwrite=False, on_epoch=None):
    assert not out_path.exists()
    for ep in range(1, cfg.epochs + 1):
        if on_epoch:
            on_epoch(ep, 0.1 / ep, None if val_images is None else 0.2 / ep)
    out_path.write_bytes(b"fake-checkpoint")
    return {"config": {}, "best_monitored_loss": 0.01, "seconds": 0.1, "device": "cpu", "n_parameters": 123,
            "history": {"train_loss": [0.1], "val_loss": [None], "lr": [3e-4]}, "n_val_seen": None if val_images is None else len(val_images)}


def fake_loader(path, device="cpu"):
    assert path.read_bytes() == b"fake-checkpoint"
    return (lambda imgs: imgs.reshape(len(imgs), 8, 4, 8, 4).mean(axis=(2, 4)).reshape(len(imgs), 64)), {}


@pytest.fixture
def pipe(client, monkeypatch):
    monkeypatch.setattr(W, "get_train_fn", lambda: fake_train)
    monkeypatch.setattr(W, "get_model_loader", lambda: fake_loader)
    ds = client.post("/api/datasets", json={"name": "d", "source": "synthetic"}).json()["id"]
    files = [("files", (f"planet{i // 4}_{i:05d}_1250.fits", ring_fits(8 if i % 2 == 0 else 24, i, CDELT2=-1e-6, BUNIT="Jy/beam")))
             for i in range(24)]
    statuses = []
    for k in range(0, 24, 5):                      # test settings cap requests at 5 files
        statuses += [r["status"] for r in client.post(f"/api/datasets/{ds}/upload", files=files[k:k + 5]).json()["results"]]
    assert statuses == ["stored"] * 24
    pre = client.post("/api/preprocessing/run", json={"dataset_id": ds, "preset": "flux_preserving", "target_size": 32}).json()
    assert client.get(f"/api/jobs/{pre['id']}").json()["status"] == "completed"
    client.ds, client.pre_job = ds, pre["id"]
    return client


def run_id(c):  # preprocessing run id (single run in these tests)
    from backend.app.models import PreprocessingRun
    with c.app.state.session_factory() as db:
        return db.query(PreprocessingRun).first().id


def train(c, **kw):
    body = {"preprocessing_run_id": run_id(c), "model_name": "m1", "epochs": 3, "latent_dim": 64, **kw}
    r = c.post("/api/training/start", json=body)
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_training_registers_model_without_overwriting(pipe):
    j1, j2 = train(pipe), train(pipe)
    assert pipe.get(f"/api/training/{j1}/status").json()["status"] == "completed"
    models = pipe.get("/api/models").json()
    assert models["total"] == 2 and models["items"][0]["latent_dim"] == 64 and models["items"][0]["img_size"] == 32
    assert len({p.name for p in (pipe.storage_root / "models").iterdir()}) == 2        # separate files
    assert pipe.get("/api/models/1").json()["training_config"]["epochs"] == 3


def test_training_validation_and_group_val_split(pipe):
    rid = run_id(pipe)
    for bad in ({"epochs": 0}, {"latent_dim": 1}, {"lr": -1}, {"val_fraction": 0.9}, {"device": "tpu"}):
        assert pipe.post("/api/training/start", json={"preprocessing_run_id": rid, "model_name": "x", **bad}).status_code == 422
    assert pipe.post("/api/training/start", json={"preprocessing_run_id": 99, "model_name": "x"}).status_code == 404
    j = train(pipe, val_fraction=0.25)
    m = pipe.get("/api/models/1").json()["training_summary"]
    assert m["n_val"] > 0 and m["n_train"] + m["n_val"] == 24


def test_cancel_running_job_removes_checkpoint(pipe, monkeypatch):
    def cancelling_train(images, out_path, cfg, **kw):
        out_path.write_bytes(b"partial")
        with pipe.app.state.session_factory() as db:               # simulate the user pressing cancel mid-run
            from backend.app.models import Job
            job = db.query(Job).filter(Job.kind == "training").one(); job.status = "cancelling"; db.commit()
        kw["on_epoch"](1, 0.1, None)
    monkeypatch.setattr(W, "get_train_fn", lambda: cancelling_train)
    j = train(pipe)
    assert pipe.get(f"/api/training/{j}/status").json()["status"] == "cancelled"
    assert pipe.get("/api/models").json()["total"] == 0 and list((pipe.storage_root / "models").iterdir()) == []


def test_cancel_endpoint_states(pipe):
    from backend.app.models import Job
    with pipe.app.state.session_factory() as db:
        db.add(Job(kind="training", status="queued", owner_id=pipe.user_id)); db.commit()
    assert pipe.post("/api/training/1000/cancel").status_code == 404
    queued = pipe.get("/api/jobs", params={"kind": "training"}).json()["items"][0]["id"]
    assert pipe.post(f"/api/training/{queued}/cancel").json()["status"] == "cancelled"
    done = train(pipe)
    assert pipe.post(f"/api/training/{done}/cancel").status_code == 409


def test_failed_training_is_reported(pipe, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(W, "get_train_fn", lambda: boom)
    j = pipe.get(f"/api/training/{train(pipe)}/status").json()
    assert j["status"] == "failed" and "CUDA out of memory" in j["error"]
    assert list((pipe.storage_root / "models").iterdir()) == []


def extract(c):
    train(c)
    r = c.post("/api/features/extract", json={"preprocessing_run_id": run_id(c), "model_version_id": 1})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_feature_extraction_summary_csv_and_mismatch(pipe):
    jid = extract(pipe)
    s = pipe.get(f"/api/features/{jid}").json()
    assert s["n_images"] == 24 and s["latent_dim"] == 64 and len(s["preview"]) == 5 and "stats" in s
    csv_rows = pipe.get(f"/api/features/{jid}/csv").text.strip().splitlines()
    assert len(csv_rows) == 25 and csv_rows[0].startswith("image_id,filename,z0,z1") and "planet0_00000_1250.fits" in csv_rows[1]
    pre2 = pipe.post("/api/preprocessing/run", json={"dataset_id": pipe.ds, "target_size": 64}).json()
    from backend.app.models import PreprocessingRun
    with pipe.app.state.session_factory() as db:
        rid2 = db.query(PreprocessingRun).filter(PreprocessingRun.job_id == pre2["id"]).one().id
    assert pipe.post("/api/features/extract", json={"preprocessing_run_id": rid2, "model_version_id": 1}).status_code == 422
    assert pipe.get("/api/features/999").status_code == 404


def cluster(c, **kw):
    fid = extract(c)
    r = c.post("/api/clustering/run", json={"feature_extraction_id": 1, "seed": 7, **kw})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_clustering_with_too_few_images_is_refused_with_a_clear_reason(pipe):
    extract(pipe)
    from backend.app.models import FeatureExtraction
    with pipe.app.state.session_factory() as db:
        db.query(FeatureExtraction).one().n_images = 9             # one image short of the minimum
        db.commit()
    for url in ("/api/clustering/run", "/api/validation/sensitivity"):
        r = pipe.post(url, json={"feature_extraction_id": 1})
        assert r.status_code == 422, url
        assert "at least 10 images" in r.json()["detail"] and "has 9" in r.json()["detail"]      # says what is wrong and the count


def test_clustering_results_and_honest_metrics(pipe):
    jid = cluster(pipe, run_stability=True)
    assert pipe.get(f"/api/jobs/{jid}").json()["status"] == "completed"
    res = pipe.get(f"/api/clustering/{jid}/results").json()
    labels = {c["label"] for c in res["clusters"]}
    assert len(labels - {-1}) == res["metrics"]["n_clusters"] >= 2          # count comes from the algorithm
    assert sum(c["size"] for c in res["clusters"]) == 24 and res["assignments"]["total"] == 24
    assert "not accuracy" in res["metrics_note"] and res["config"]["seed"] == 7 and res["stability"]["pairwise_ari_mean"] >= 0
    assert all(c["annotation"] is None for c in res["clusters"])             # no auto-generated interpretations
    first = res["assignments"]["items"][0]
    assert len(first["umap"]) == 2 and 0 <= first["probability"] <= 1
    one = pipe.get(f"/api/clustering/{jid}/results", params={"label": res["clusters"][0]["label"], "limit": 2}).json()
    assert len(one["assignments"]["items"]) <= 2


def test_cluster_detail_annotation_and_external_metrics(pipe):
    jid = cluster(pipe, umap_n_components=3)
    res = pipe.get(f"/api/clustering/{jid}/results").json()
    assert len(res["assignments"]["items"][0]["umap"]) == 3
    cid = res["clusters"][-1]["id"]
    assert pipe.patch(f"/api/clusters/{cid}", json={"annotation": "inclined disks?"}).json()["annotation"] == "inclined disks?"
    d = pipe.get(f"/api/clusters/{cid}").json()
    assert d["annotation"] == "inclined disks?" and d["size"] == len(d["members"])
    ext = pipe.get(f"/api/clustering/{jid}/external").json()
    assert ext["n_reference_groups"] == 6 and -1 <= ext["ari"] <= 1 and "not planet-detection performance" in ext["note"]
    assert pipe.get(f"/api/clustering/{jid}/external", params={"pattern": "("}).status_code == 422
    assert pipe.get("/api/clusters/999").status_code == 404


def test_clustering_errors(pipe):
    assert pipe.post("/api/clustering/run", json={"feature_extraction_id": 5}).status_code == 404
    jid = extract(pipe)
    assert pipe.post("/api/clustering/run", json={"feature_extraction_id": 1, "umap_n_components": 5}).status_code == 422
    assert pipe.get("/api/clustering/999/results").status_code == 404
    from backend.app.models import Job
    with pipe.app.state.session_factory() as db:
        db.add(Job(kind="clustering", status="failed", error="boom", owner_id=pipe.user_id)); db.commit()
    r = pipe.get("/api/clustering/1000/results")
    assert r.status_code in (404, 409)


def test_morphology_endpoint(pipe):
    iid = pipe.get(f"/api/datasets/{pipe.ds}/images", params={"q": "planet0_00000"}).json()["items"][0]["id"]
    m = pipe.get(f"/api/images/{iid}/morphology", params={"n_bins": 40}).json()
    assert m["radius_unit"] == "arcsec" and m["intensity_unit"] == "Jy/beam" and len(m["radial_profile"]["r"]) == 40
    assert m["parameters"]["n_bins"] == 40 and "not integrated flux" in m["pixel_sum_note"]
    assert any("not de-projected" in w for w in m["warnings"]) and "not evidence of planets" in m["candidates"]["note"]
    m2 = pipe.get(f"/api/images/{iid}/morphology", params={"inclination_deg": 40, "pa_deg": 10, "center_y": 31.5, "center_x": 31.5}).json()
    assert m2["center_yx"] == [31.5, 31.5] and m2["parameters"]["inclination_deg"] == 40
    assert pipe.get(f"/api/images/{iid}/morphology", params={"inclination_deg": 40}).status_code == 422
    assert pipe.get(f"/api/images/{iid}/morphology", params={"center_y": 3}).status_code == 422
    assert pipe.get("/api/images/999/morphology").status_code == 404


def test_cluster_mean_image(pipe):
    jid = cluster(pipe)
    res = pipe.get(f"/api/clustering/{jid}/results").json()
    c = res["clusters"][0]
    r = pipe.get(f"/api/clusters/{c['id']}/mean-image", params={"cmap": "viridis", "size": 64})
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG" and r.headers["x-members"] == str(c["size"])
    assert pipe.get(f"/api/clusters/{c['id']}/mean-image", params={"cmap": "bad"}).status_code == 422
    assert pipe.get("/api/clusters/999/mean-image").status_code == 404


def test_list_runs_and_extractions(pipe):
    runs = pipe.get("/api/preprocessing-runs").json()
    assert len(runs) == 1 and runs[0]["n_images"] == 24 and runs[0]["config"]["target_size"] == 32
    assert pipe.get("/api/features").json() == []
    extract(pipe)
    fe = pipe.get("/api/features").json()
    assert len(fe) == 1 and fe[0]["latent_dim"] == 64 and fe[0]["model_version_id"] == 1


def test_cluster_medoid_is_a_real_member_and_two_cluster_comparison(pipe):
    jid = cluster(pipe)
    result = pipe.get(f"/api/clustering/{jid}/results").json()
    non_noise = [c for c in result["clusters"] if c["label"] >= 0]
    assert len(non_noise) >= 2
    medoid = pipe.get(f"/api/clusters/{non_noise[0]['id']}/medoid-image", params={"size": 64})
    assert medoid.status_code == 200 and medoid.content[:4] == b"\x89PNG"
    assert medoid.headers.get("x-representative-method") == "latent-centroid-medoid"
    compared = pipe.get("/api/clusters/compare", params=[("cluster_ids", non_noise[0]["id"]),
                                                          ("cluster_ids", non_noise[1]["id"])])
    assert compared.status_code == 200, compared.text
    body = compared.json()
    assert len(body["clusters"]) == 2 and "ring_fraction" in body["differences"]
    assert "not hypothesis tests" in body["note"]


def test_requested_group_validation_fails_instead_of_silently_skipping(pipe):
    from backend.app.models import Image
    with pipe.app.state.session_factory() as db:
        images = db.query(Image).filter(Image.dataset_id == pipe.ds).all()
        for image in images:
            image.original_filename = image.original_filename.replace("planet", "observation")
        db.commit()
    job_id = train(pipe, val_fraction=0.25)
    status = pipe.get(f"/api/training/{job_id}/status").json()
    assert status["status"] == "failed"
    assert "Group pattern did not match" in status["error"]
    assert pipe.get("/api/models").json()["total"] == 0


def test_cluster_radial_profiles_cover_every_non_noise_cluster(pipe):
    jid = cluster(pipe)
    body = pipe.get(f"/api/clustering/{jid}/radial-profiles").json()
    results = pipe.get(f"/api/clustering/{jid}/results").json()
    expected = {c["label"]: c["size"] for c in results["clusters"] if c["label"] >= 0}
    assert {c["label"]: c["n"] for c in body["clusters"]} == expected                      # same members as the cluster list, noise excluded
    assert body["bins"] == 50 and len(body["radius"]) == 50
    assert all(0 < a < b <= 1 for a, b in zip(body["radius"], body["radius"][1:])) and 0 < body["radius"][0] < body["radius"][1]
    for c in body["clusters"]:
        assert len(c["mean"]) == len(c["std"]) == 50 and c["cluster_id"] is not None
        assert all(s is None or s >= 0 for s in c["std"]) and any(m is not None for m in c["mean"])
    assert "not physical radii" in body["note"] and body["radius_unit"] == "fraction of the image half-width"


def test_cluster_radial_profiles_respect_the_requested_resolution_and_validate_it(pipe):
    jid = cluster(pipe)
    assert len(pipe.get(f"/api/clustering/{jid}/radial-profiles", params={"bins": 20}).json()["radius"]) == 20
    assert pipe.get(f"/api/clustering/{jid}/radial-profiles", params={"bins": 5}).status_code == 422
    assert pipe.get(f"/api/clustering/{jid}/radial-profiles", params={"bins": 500}).status_code == 422
    assert pipe.get("/api/clustering/999/radial-profiles").status_code == 404


def test_cluster_radial_profiles_are_private_to_their_owner(pipe):
    jid = cluster(pipe)
    pipe.post("/api/auth/logout")
    assert pipe.post("/api/auth/register", json={"email": "other@example.org", "password": "correct-horse-battery-2"}).status_code == 201
    assert pipe.get(f"/api/clustering/{jid}/radial-profiles").status_code == 404

