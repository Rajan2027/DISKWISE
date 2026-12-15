"""Regression tests for the issues found in the codebase audit."""
import glob
import os
import time
from datetime import timedelta

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.workers.jobs import scrub_error
from backend.tests.conftest import client  # noqa: F401
from backend.tests.test_pipeline import cluster, extract, pipe, ring_fits, run_id, train  # noqa: F401

PW = "correct-horse-battery-1"


def _app(tmp_path, **kw):
    s = Settings(database_url=f"sqlite:///{tmp_path/'t.db'}", storage_dir=tmp_path / "s", cors_origins=(),
                 auth_secret_key="test-secret-key-at-least-32-characters-long", **kw)
    return create_app(s)


def test_rate_limit_is_per_client_when_proxy_trusted(tmp_path):
    with TestClient(_app(tmp_path, trust_proxy=True)) as c:
        codes_a = [c.post("/api/auth/register", headers={"X-Real-IP": "10.0.0.1"},
                          json={"email": f"a{i}@example.org", "password": PW}).status_code for i in range(6)]
        other = c.post("/api/auth/register", headers={"X-Real-IP": "10.0.0.2"}, json={"email": "b@example.org", "password": PW})
    assert codes_a[:5] == [201] * 5 and codes_a[5] == 429
    assert other.status_code == 201          # a different client is not locked out by the first one


def test_forwarded_header_is_ignored_unless_proxy_trusted(tmp_path):
    with TestClient(_app(tmp_path)) as c:       # trust_proxy defaults to False: header cannot be spoofed
        codes = [c.post("/api/auth/register", headers={"X-Real-IP": f"10.0.0.{i}"},
                        json={"email": f"s{i}@example.org", "password": PW}).status_code for i in range(6)]
    assert codes[-1] == 429


def test_security_headers_present(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "default-src 'none'" in h["content-security-policy"] and h["referrer-policy"] == "no-referrer"


def test_session_has_absolute_lifetime(client):
    from backend.app.models import AuthSession
    with client.app.state.session_factory() as db:
        s = db.query(AuthSession).first()
        s.created_at = s.created_at - timedelta(days=client.app.state.settings.auth_session_max_days + 1)
        db.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def test_scrub_error_hides_server_paths():
    msg = scrub_error("[Errno 2] No such file or directory: '/data/storage/processed/abc.npz' and /home/app/x/y.py")
    assert "/data/storage" not in msg and "/home/app" not in msg and "<storage>" in msg


def test_missing_artifact_error_does_not_leak_path(pipe):
    train(pipe)
    for f in glob.glob(str(pipe.storage_root / "processed" / "*.npz")):
        os.remove(f)
    j = pipe.post("/api/features/extract", json={"preprocessing_run_id": run_id(pipe), "model_version_id": 1}).json()
    err = pipe.get(f"/api/jobs/{j['id']}").json()["error"]
    assert err and str(pipe.storage_root) not in err


def test_external_regex_cannot_hang_the_server(pipe):
    from backend.app.models import Image
    jid = cluster(pipe)
    with pipe.app.state.session_factory() as db:
        for img in db.query(Image).all():
            img.original_filename = "a" * 40 + "!"
        db.commit()
    t = time.perf_counter()
    r = pipe.get(f"/api/clustering/{jid}/external", params={"pattern": r"^(a+)+$"})
    assert r.status_code == 422 and time.perf_counter() - t < 10
    assert pipe.get(f"/api/clustering/{jid}/external", params={"pattern": "(["}).status_code == 422
    assert pipe.get(f"/api/clustering/{jid}/external", params={"pattern": "no-group"}).status_code == 422
    assert pipe.get(f"/api/clustering/{jid}/external", params={"pattern": r"^(zzz)"}).status_code == 422   # unmatched: not a 500


def test_feature_csv_blocks_formula_injection(pipe):
    from backend.app.models import Image
    jid = extract(pipe)
    with pipe.app.state.session_factory() as db:
        db.query(Image).first().original_filename = "=HYPERLINK(\"http://x\")"
        db.commit()
    assert pipe.get(f"/api/features/{jid}/csv").text.splitlines()[1].split(",")[1].startswith("\"'=")


def test_cluster_compare_route_is_reachable(pipe):
    jid = cluster(pipe)
    ids = [c["id"] for c in pipe.get(f"/api/clustering/{jid}/results").json()["clusters"] if c["label"] >= 0][:2]
    r = pipe.get("/api/clusters/compare", params=[("cluster_ids", ids[0]), ("cluster_ids", ids[1])])
    assert r.status_code == 200


def test_inference_reports_null_fractions_for_flat_image(pipe):
    import io
    import numpy as np
    from astropy.io import fits
    jid = cluster(pipe)
    b = io.BytesIO(); fits.PrimaryHDU(np.zeros((64, 64), dtype=">f4")).writeto(b)
    r = pipe.post(f"/api/inference/predict?clustering_job_id={jid}", files=[("files", ("flat.fits", b.getvalue()))])
    assert r.status_code == 200 and r.json()["results"][0]["morphology"]["ring_fraction"] is None


def test_deleting_dataset_removes_derived_jobs(pipe):
    jid = cluster(pipe)
    assert pipe.delete(f"/api/datasets/{pipe.ds}").status_code == 204
    ids = [j["id"] for j in pipe.get("/api/jobs", params={"kind": "clustering"}).json()["items"]]
    assert jid not in ids
    assert pipe.get(f"/api/clustering/{jid}/results").status_code == 404


def test_dataset_delete_blocked_while_jobs_active(pipe):
    from backend.app.models import Job
    with pipe.app.state.session_factory() as db:
        job = db.query(Job).first(); job.status = "running"; db.commit()
    assert pipe.delete(f"/api/datasets/{pipe.ds}").status_code == 409


def test_training_validation_uses_custom_group_pattern(pipe):
    ds = pipe.post("/api/datasets", json={"name": "obsdata"}).json()["id"]
    pipe.post(f"/api/datasets/{ds}/upload", files=[("files", (f"obs_{i:03d}.fits", ring_fits(8 + i % 5, i))) for i in range(5)])
    pipe.post("/api/preprocessing/run", json={"dataset_id": ds, "preset": "flux_preserving", "target_size": 32})
    from backend.app.models import PreprocessingRun
    with pipe.app.state.session_factory() as db:
        rid = db.query(PreprocessingRun).filter(PreprocessingRun.dataset_id == ds).one().id
    base = {"preprocessing_run_id": rid, "model_name": "v", "epochs": 1, "val_fraction": 0.4}
    bad = pipe.post("/api/training/start", json={**base, "group_pattern": "(["})
    assert bad.status_code == 422
    ok = pipe.post("/api/training/start", json={**base, "group_pattern": r"^obs_\d{2}(\d)"}).json()
    assert pipe.get(f"/api/jobs/{ok['id']}").json()["status"] == "completed"
