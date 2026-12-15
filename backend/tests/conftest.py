import io, pathlib, sys

import numpy as np
import pytest
from astropy.io import fits
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from backend.app.config import Settings
from backend.app.main import create_app


@pytest.fixture
def client(tmp_path):
    s = Settings(database_url=f"sqlite:///{tmp_path/'t.db'}", storage_dir=tmp_path / "store",
                 max_upload_bytes=2 * 1024 * 1024, max_files_per_request=5, cors_origins=(), auth_secret_key="test-secret-key-at-least-32-characters-long")
    app = create_app(s)
    with TestClient(app) as c:
        c.storage_root = tmp_path / "store"
        registered = c.post("/api/auth/register", json={"email": "researcher@example.org", "password": "correct-horse-battery-1"})
        assert registered.status_code == 201, registered.text
        c.user_id = registered.json()["id"]
        yield c


def fits_bytes(shape=(4, 1, 1, 64, 64), seed=0, **hdr) -> bytes:
    rng = np.random.default_rng(seed)
    y, x = np.indices(shape[-2:])
    disk = np.exp(-0.5 * ((np.hypot(y - 32, x - 32) - 15) / 4) ** 2)
    data = np.broadcast_to(disk, shape).astype(">f4") + rng.normal(0, 0.01, shape).astype(">f4")
    h = fits.PrimaryHDU(data)
    for k, v in hdr.items():
        h.header[k] = v
    buf = io.BytesIO(); h.writeto(buf)
    return buf.getvalue()
