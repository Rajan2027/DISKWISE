import json

from backend.tests.test_pipeline import cluster, extract, fake_loader, fake_train, pipe, run_id, train  # noqa: F401


def test_report_formats_and_content(pipe):
    jid = cluster(pipe, run_stability=True)
    res = pipe.get(f"/api/clustering/{jid}/results").json()
    pipe.patch(f"/api/clusters/{res['clusters'][0]['id']}", json={"annotation": "<script>alert(1)</script>"})
    r = pipe.get(f"/api/analysis/{jid}/report")
    rep = json.loads(r.text)
    assert r.headers["content-type"].startswith("application/json") and "attachment" in r.headers["content-disposition"]
    for k in ("dataset", "preprocessing", "model", "feature_extraction", "pca", "clustering", "clusters", "assignments", "limitations", "software_versions"):
        assert k in rep
    assert rep["dataset"]["source"] == "synthetic" and rep["model"]["latent_dim"] == 64 and len(rep["assignments"]) == 24
    assert rep["clustering"]["config"]["seed"] == 7 and rep["clustering"]["stability"] is not None
    text = " ".join(rep["limitations"])
    assert "synthetic" in text and "not detections" in text and "no robustness experiments" in text.lower() and "validation split" in text
    assert "umap-learn" in rep["software_versions"]
    h = pipe.get(f"/api/analysis/{jid}/report", params={"format": "html"})
    assert h.status_code == 200 and "<script>alert" not in h.text and "&lt;script&gt;" in h.text and "data:image/png;base64" in h.text
    assert "default-src 'none'" in h.headers["content-security-policy"]
    assert pipe.get(f"/api/analysis/{jid}/report", params={"format": "pdf"}).content[:5] == b"%PDF-"
    assert pipe.get(f"/api/analysis/{jid}/report", params={"format": "png"}).content[:4] == b"\x89PNG"
    assert pipe.get(f"/api/analysis/{jid}/report", params={"format": "docx"}).status_code == 422


def test_csv_rows_and_formula_injection_guard(pipe):
    jid = cluster(pipe)
    cid = pipe.get(f"/api/clustering/{jid}/results").json()["clusters"][0]["id"]
    pipe.patch(f"/api/clusters/{cid}", json={"annotation": "=HYPERLINK(\"http://x\")"})
    lines = pipe.get(f"/api/analysis/{jid}/report", params={"format": "csv"}).text.strip().splitlines()
    assert len(lines) == 25 and lines[0].startswith("image_id,filename,cluster")
    assert any("'=HYPERLINK" in l for l in lines) and not any(",=HYPERLINK" in l for l in lines)


def test_report_errors(pipe):
    assert pipe.get("/api/analysis/999/report").status_code == 404
    assert pipe.get(f"/api/analysis/{pipe.pre_job}/report").status_code == 409      # a preprocessing job has no clustering results


def test_rerun_creates_new_job_and_keeps_original(pipe):
    jid = cluster(pipe, seed=3)
    new = pipe.post(f"/api/jobs/{jid}/rerun").json()
    assert new["id"] != jid and new["params"] == pipe.get(f"/api/jobs/{jid}").json()["params"]
    assert pipe.get(f"/api/jobs/{new['id']}").json()["status"] == "completed"
    assert pipe.get(f"/api/jobs/{jid}").json()["status"] == "completed"
    a = pipe.get(f"/api/clustering/{jid}/results").json()["assignments"]["items"]
    b = pipe.get(f"/api/clustering/{new['id']}/results").json()["assignments"]["items"]
    assert [x["label"] for x in a] == [x["label"] for x in b]                       # same seed -> same labels
    assert pipe.post("/api/jobs/9999/rerun").status_code == 404


def test_rerun_rejects_active_job(pipe):
    from backend.app.models import Job
    with pipe.app.state.session_factory() as db:
        db.add(Job(kind="clustering", status="running", params={}, owner_id=pipe.user_id)); db.commit()
    jid = pipe.get("/api/jobs", params={"status": "running"}).json()["items"][0]["id"]
    assert pipe.post(f"/api/jobs/{jid}/rerun").status_code == 409
