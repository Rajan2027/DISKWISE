"""End-to-end with REAL PyTorch (no fakes): upload -> preprocess -> train -> extract -> cluster -> validate -> report."""
import pytest

pytest.importorskip("torch")
from backend.tests.test_pipeline import ring_fits  # noqa: E402


def test_full_pipeline_with_real_torch(client):
    ds = client.post("/api/datasets", json={"name": "real-torch", "source": "synthetic"}).json()["id"]
    files = [("files", (f"planet{i // 4}_{i:05d}_1250.fits", ring_fits(7 if i % 2 == 0 else 22, i))) for i in range(24)]
    for k in range(0, 24, 5):
        assert all(r["status"] == "stored" for r in client.post(f"/api/datasets/{ds}/upload", files=files[k:k + 5]).json()["results"])
    pre = client.post("/api/preprocessing/run", json={"dataset_id": ds, "preset": "flux_preserving", "target_size": 32}).json()
    assert client.get(f"/api/jobs/{pre['id']}").json()["status"] == "completed"
    t = client.post("/api/training/start", json={"preprocessing_run_id": 1, "model_name": "tiny", "epochs": 4, "batch_size": 8,
                                                 "latent_dim": 8, "val_fraction": 0.25, "device": "cpu"}).json()
    tj = client.get(f"/api/training/{t['id']}/status").json()
    assert tj["status"] == "completed", tj["error"]
    m = client.get("/api/models/1").json()
    assert m["latent_dim"] == 8 and m["img_size"] == 32 and m["training_summary"]["n_val"] > 0 and m["n_parameters"] > 0
    e = client.post("/api/features/extract", json={"preprocessing_run_id": 1, "model_version_id": 1}).json()
    assert client.get(f"/api/jobs/{e['id']}").json()["status"] == "completed"
    assert client.get(f"/api/features/{e['id']}").json()["latent_dim"] == 8
    c = client.post("/api/clustering/run", json={"feature_extraction_id": 1, "seed": 1}).json()
    cj = client.get(f"/api/jobs/{c['id']}").json()
    assert cj["status"] == "completed", cj["error"]
    v = client.post("/api/validation/run", json={"model_version_id": 1, "preprocessing_run_id": 1, "max_images": 12}).json()
    vj = client.get(f"/api/jobs/{v['id']}").json()
    assert vj["status"] == "completed", vj["error"]
    kinds = {r["kind"]: r for r in client.get("/api/validation/results").json()}
    assert set(kinds) == {"rotation", "noise", "brightness", "resolution"}
    assert -1 <= kinds["rotation"]["results"]["baseline_between_images_mean_cosine"] <= 1
    rep = client.get(f"/api/analysis/{c['id']}/report", params={"format": "pdf"})
    assert rep.content[:5] == b"%PDF-"
