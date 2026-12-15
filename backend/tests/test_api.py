import numpy as np
import pytest

from .conftest import fits_bytes


def mk(client, name="synth", **kw):
    r = client.post("/api/datasets", json={"name": name, "source": "synthetic", **kw})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def up(client, ds, files, **params):
    return client.post(f"/api/datasets/{ds}/upload", files=[("files", f) for f in files], params=params)


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_dataset_crud_and_validation(client):
    ds = mk(client, "A")
    assert client.post("/api/datasets", json={"name": "A"}).status_code == 409          # unique name
    assert client.post("/api/datasets", json={"name": ""}).status_code == 422
    assert client.post("/api/datasets", json={"name": "B", "source": "bogus"}).status_code == 422
    assert client.get(f"/api/datasets/{ds}").json()["n_images"] == 0
    assert client.get("/api/datasets/999").status_code == 404
    mk(client, "Zeta")
    page = client.get("/api/datasets", params={"q": "ze"}).json()
    assert page["total"] == 1 and page["items"][0]["name"] == "Zeta"
    assert client.get("/api/datasets", params={"limit": 0}).status_code == 422


def test_upload_store_metadata_and_duplicates(client):
    ds = mk(client)
    good = fits_bytes(BUNIT="Jy/beam")
    r = up(client, ds, [("a.fits", good), ("b.fits", fits_bytes(seed=1)), ("a_copy.fits", good)]).json()["results"]
    assert [x["status"] for x in r] == ["stored", "stored", "duplicate"]       # content hash, not name
    imgs = client.get(f"/api/datasets/{ds}/images").json()
    assert imgs["total"] == 2
    one = imgs["items"][0]
    assert one["height"] == one["width"] == 64 and one["original_shape"] == [4, 1, 1, 64, 64]
    assert one["meta"]["wavelength_um"] is None and any("wavelength" in w for w in one["warnings"])
    assert "storage_key" not in one and "storage_path" not in one           # private paths never exposed
    assert client.get(f"/api/datasets/{ds}").json()["n_images"] == 2


def test_upload_rejections_and_cleanup(client):
    ds = mk(client)
    r = up(client, ds, [("bad.fits", b"not fits"), ("x.txt", fits_bytes()), ("empty.fits", b""),
                        ("big.fits", b"\0" * (2 * 1024 * 1024 + 10))]).json()["results"]
    assert [x["status"] for x in r] == ["rejected"] * 4
    assert "limit" in r[3]["detail"]
    assert client.get(f"/api/datasets/{ds}/images").json()["total"] == 0
    assert list((client.storage_root / "staging").iterdir()) == []            # temp files cleaned
    assert list((client.storage_root / "raw").iterdir()) == []


def test_upload_limits_and_hostile_filename(client):
    ds = mk(client)
    assert up(client, ds, [(f"{i}.fits", fits_bytes(seed=i)) for i in range(6)]).status_code == 413
    r = up(client, ds, [("../../etc/passwd.fits", fits_bytes(seed=9))]).json()["results"][0]
    assert r["status"] == "stored"
    name = client.get(f"/api/datasets/{ds}/images").json()["items"][0]["original_filename"]
    assert name == "passwd.fits"
    stored = [p.name for p in (client.storage_root / "raw").iterdir()]
    assert len(stored) == 1 and len(stored[0]) == 37 and stored[0].endswith(".fits")  # uuid hex key
    assert up(client, 999, [("a.fits", fits_bytes())]).status_code == 404


def test_preview_and_download(client):
    ds = mk(client)
    iid = up(client, ds, [("a.fits", fits_bytes())]).json()["results"][0]["image_id"]
    r = client.get(f"/api/images/{iid}/preview", params={"scaling": "zscale", "cmap": "viridis", "size": 128})
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n" and r.headers["x-scaling"] == "zscale"
    assert client.get(f"/api/images/{iid}/preview", params={"scaling": "nope"}).status_code == 422
    assert client.get(f"/api/images/{iid}/preview", params={"cmap": "../x"}).status_code == 422
    d = client.get(f"/api/images/{iid}/download")
    assert d.status_code == 200 and d.content == fits_bytes()                  # original byte-identical
    assert client.get("/api/images/999/preview").status_code == 404


def test_preprocessing_job_lifecycle_and_provenance(client):
    ds = mk(client)
    up(client, ds, [(f"p{i}.fits", fits_bytes(seed=i)) for i in range(3)])
    r = client.post("/api/preprocessing/run", json={"dataset_id": ds, "preset": "flux_preserving", "target_size": 32})
    assert r.status_code == 202
    jid = r.json()["id"]
    job = client.get(f"/api/preprocessing/{jid}").json()          # TestClient has run the background task
    assert job["status"] == "completed" and job["progress"] == 1.0
    assert job["result"]["n_processed"] == 3 and job["result"]["n_failed"] == 0
    assert job["params"]["preset"] == "flux_preserving" and "diskwise_core" in job["software_versions"]
    bundle = list((client.storage_root / "processed").glob("*.npz"))
    assert len(bundle) == 1
    z = np.load(bundle[0])
    assert z["images"].shape == (3, 32, 32) and z["images"].max() <= 1.0 + 1e-6
    assert client.get("/api/jobs", params={"status": "completed"}).json()["total"] == 1


def test_preprocessing_errors(client):
    assert client.post("/api/preprocessing/run", json={"dataset_id": 5}).status_code == 404
    ds = mk(client)
    assert client.post("/api/preprocessing/run", json={"dataset_id": ds, "target_size": 100}).status_code == 422
    jid = client.post("/api/preprocessing/run", json={"dataset_id": ds}).json()["id"]
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "failed" and "no images" in job["error"].lower()


def test_delete_job_keeps_dataset_and_raw_files(client):
    ds = mk(client)
    up(client, ds, [("a.fits", fits_bytes())])
    jid = client.post("/api/preprocessing/run", json={"dataset_id": ds, "target_size": 32}).json()["id"]
    assert client.delete(f"/api/jobs/{jid}").status_code == 204
    assert client.get(f"/api/jobs/{jid}").status_code == 404
    assert list((client.storage_root / "processed").iterdir()) == []         # derived output removed
    assert client.get(f"/api/datasets/{ds}").json()["n_images"] == 1          # dataset intact
    assert len(list((client.storage_root / "raw").iterdir())) == 1            # raw FITS intact


def test_delete_dataset_removes_files_and_rows(client):
    ds = mk(client)
    up(client, ds, [("a.fits", fits_bytes())])
    client.post("/api/preprocessing/run", json={"dataset_id": ds, "target_size": 32})
    assert client.delete(f"/api/datasets/{ds}").status_code == 204
    assert list((client.storage_root / "raw").iterdir()) == []
    assert list((client.storage_root / "processed").iterdir()) == []
    assert client.get(f"/api/datasets/{ds}").status_code == 404


def test_storage_rejects_bad_keys(client):
    from backend.app.services.storage import Storage
    s = Storage(client.storage_root)
    for bad in ("../x", "a" * 31, "G" * 32, ""):
        with pytest.raises(ValueError):
            s.path("raw", bad, ".fits")
    with pytest.raises(ValueError):
        s.path("etc", "a" * 32, ".fits")


def _one(client):
    ds = mk(client)
    return up(client, ds, [("a.fits", fits_bytes(BUNIT="Jy/beam"))]).json()["results"][0]["image_id"]


def test_preprocess_info_and_processed_png(client):
    iid = _one(client)
    info = client.get(f"/api/images/{iid}/preprocess-info", params={"preset": "legacy", "target_size": 32}).json()
    assert info["raw"]["shape"] == [64, 64] and info["processed"]["shape"] == [32, 32] and info["raw"]["unit"] == "Jy/beam"
    assert info["parameters"]["normalization"] == "zscale" and any("normalize" in s for s in info["steps"])
    flux = client.get(f"/api/images/{iid}/preprocess-info", params={"preset": "flux_preserving", "target_size": 32}).json()
    assert flux["scale_factor"] is not None and flux["parameters"]["background"] == "none"
    png = client.get(f"/api/images/{iid}/processed", params={"preset": "flux_preserving", "target_size": 32})
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    assert client.get(f"/api/images/{iid}/preprocess-info", params={"preset": "x"}).status_code == 422
    assert client.get(f"/api/images/{iid}/processed", params={"target_size": 100}).status_code == 422
    assert client.get("/api/images/999/processed").status_code == 404


def test_augment_preview_kinds_and_validation(client):
    iid = _one(client)
    bodies = {}
    for kind in ("original", "rotate", "hflip", "vflip", "noise", "brightness"):
        r = client.get(f"/api/images/{iid}/augment-preview", params={"kind": kind, "angle": 90, "target_size": 32})
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG", kind
        bodies[kind] = r.content
    assert bodies["rotate"] != bodies["original"] and bodies["noise"] != bodies["original"]
    again = client.get(f"/api/images/{iid}/augment-preview", params={"kind": "noise", "seed": 0, "target_size": 32}).content
    assert again == bodies["noise"]                                      # same seed -> identical
    for bad in ({"kind": "blur"}, {"angle": 400}, {"sigma": 1}, {"factor": 3}):
        assert client.get(f"/api/images/{iid}/augment-preview", params=bad).status_code == 422
