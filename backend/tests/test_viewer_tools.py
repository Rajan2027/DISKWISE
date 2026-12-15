"""Viewer tools: histogram, custom cuts and stretch, region and 3x3 statistics, sigma clipping, image cache."""
import io

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image as PILImage

from backend.app.api import images as images_api
from .test_api import mk, up


def fits_from(arr, **hdr) -> bytes:
    h = fits.PrimaryHDU(np.asarray(arr, dtype=">f4"))
    for k, v in hdr.items():
        h.header[k] = v
    buf = io.BytesIO(); h.writeto(buf)
    return buf.getvalue()


def put(client, arr, name="v.fits", **hdr):
    ds = mk(client)
    result = up(client, ds, [(name, fits_from(arr, **hdr))]).json()["results"][0]
    assert result["status"] == "stored", result
    return result["image_id"]


def ramp(n=64):                                   # value = column / (n-1): 0 on the left edge, 1 on the right edge
    return np.tile(np.linspace(0, 1, n), (n, 1))


def gray_pixels(client, image_id, **params):
    r = client.get(f"/api/images/{image_id}/preview", params={"cmap": "gray", "size": 64, **params})
    assert r.status_code == 200, r.text
    return np.asarray(PILImage.open(io.BytesIO(r.content)).convert("L")), r


# ---- histogram --------------------------------------------------------------------------------------------
def test_histogram_counts_every_finite_pixel_and_reports_the_scaling_limits(client):
    arr = ramp(); arr[0, 0] = np.nan
    iid = put(client, arr)
    h = client.get(f"/api/images/{iid}/histogram", params={"bins": 32}).json()
    assert len(h["counts"]) == 32 and len(h["edges"]) == 33
    assert sum(h["counts"]) + h["n_below_range"] + h["n_above_range"] == h["n_finite"] == 64 * 64 - 1
    assert h["min"] == pytest.approx(0.0, abs=1e-6) and h["max"] == pytest.approx(1.0, abs=1e-6)
    assert set(h["limits"]) == {"zscale", "percentile", "minmax", "asinh"}
    assert h["limits"]["minmax"] == pytest.approx([0.0, 1.0], abs=1e-6)
    assert all(lo < hi for lo, hi in h["limits"].values())


def test_histogram_of_a_constant_image_does_not_divide_by_zero(client):
    iid = put(client, np.full((32, 32), 5.0))
    h = client.get(f"/api/images/{iid}/histogram").json()
    assert sum(h["counts"]) == 32 * 32 and h["range"][1] > h["range"][0]


def test_histogram_rejects_a_silly_number_of_bins_and_other_accounts(client):
    iid = put(client, ramp())
    assert client.get(f"/api/images/{iid}/histogram", params={"bins": 4}).status_code == 422
    assert client.get(f"/api/images/{iid}/histogram", params={"bins": 5000}).status_code == 422
    assert client.get("/api/images/999/histogram").status_code == 404
    client.post("/api/auth/register", json={"email": "other.viewer@example.org", "password": "correct-horse-battery-3"})
    assert client.get(f"/api/images/{iid}/histogram").status_code == 404


# ---- custom cuts and stretch ------------------------------------------------------------------------------
def test_custom_cuts_clip_to_black_and_white_at_the_chosen_values(client):
    iid = put(client, ramp())
    px, r = gray_pixels(client, iid, scaling="custom", vmin=0.25, vmax=0.75)
    left, mid, right = px[:, 5].mean(), px[:, 32].mean(), px[:, -3].mean()          # values ~0.08, ~0.5, ~0.95
    assert left == 0 and right == 255
    assert 100 < mid < 156                                                           # 0.5 is half way between the cuts
    assert r.headers["x-scaling"] == "custom"


def test_each_stretch_brightens_the_midtones_in_the_expected_order(client):
    iid = put(client, ramp())
    mid = {s: gray_pixels(client, iid, scaling="custom", vmin=0.0, vmax=1.0, stretch=s)[0][:, 32].mean() for s in ("linear", "sqrt", "asinh", "log")}
    assert mid["linear"] == pytest.approx(128, abs=6)
    assert mid["linear"] < mid["sqrt"] < mid["asinh"] < mid["log"]
    assert mid["log"] == pytest.approx(0.8998 * 255, abs=6) and mid["sqrt"] == pytest.approx(np.sqrt(0.5) * 255, abs=6)


def test_stretch_can_be_combined_with_a_named_scaling_and_defaults_are_unchanged(client):
    iid = put(client, ramp())
    plain = client.get(f"/api/images/{iid}/preview", params={"scaling": "zscale", "cmap": "gray"})
    again = client.get(f"/api/images/{iid}/preview", params={"scaling": "zscale", "cmap": "gray", "stretch": "linear"})
    logged = client.get(f"/api/images/{iid}/preview", params={"scaling": "zscale", "cmap": "gray", "stretch": "log"})
    assert plain.status_code == again.status_code == logged.status_code == 200
    assert plain.content != logged.content and logged.headers["x-stretch"] == "log" and plain.headers["x-stretch"] == "scaling-default"


@pytest.mark.parametrize("params", [
    {"vmin": 0.5}, {"vmax": 0.5}, {"vmin": 0.7, "vmax": 0.7}, {"vmin": 0.9, "vmax": 0.1}, {"vmin": "nan", "vmax": 1},
    {"vmin": 0, "vmax": "inf"}, {"scaling": "custom"}, {"stretch": "cubic"}, {"scaling": "bogus"}, {"cmap": "jet"}])
def test_invalid_display_settings_are_rejected(client, params):
    iid = put(client, ramp())
    assert client.get(f"/api/images/{iid}/preview", params=params).status_code == 422


@pytest.mark.parametrize("cmap", ["cividis", "turbo", "hot", "afmhot", "gist_heat", "bone", "copper", "cool", "coolwarm", "twilight"])
def test_new_colormaps_render(client, cmap):
    iid = put(client, ramp())
    assert client.get(f"/api/images/{iid}/preview", params={"cmap": cmap}).status_code == 200


def test_every_colormap_can_be_saved_as_the_viewer_default(client):
    from backend.app.services.preview import CMAPS
    prefs = client.get("/api/settings").json()["preferences"]
    for cm in CMAPS:
        prefs["viewer"]["colormap"] = cm
        assert client.put("/api/settings", json=prefs).status_code == 200, cm


# ---- region and neighbourhood statistics ------------------------------------------------------------------
def test_region_statistics_match_numpy_and_use_exclusive_upper_bounds(client):
    rng = np.random.default_rng(3); arr = rng.normal(10, 2, (64, 64)); arr[20, 30] = np.nan
    iid = put(client, arr, BUNIT="Jy/beam")
    r = client.get(f"/api/images/{iid}/region", params={"x0": 10, "y0": 15, "x1": 40, "y1": 25}).json()
    box = arr.astype(np.float32).astype(np.float64)[15:25, 10:40]; f = box[np.isfinite(box)]
    s = r["statistics"]
    assert s["n_pixels"] == 300 and s["n_finite"] == 299 == f.size
    for k, v in (("mean", f.mean()), ("median", np.median(f)), ("std", f.std()), ("min", f.min()), ("max", f.max()), ("sum", f.sum())):
        assert s[k] == pytest.approx(v, rel=1e-6), k
    assert r["unit"] == "Jy/beam" and r["box"] == {"x0": 10, "y0": 15, "x1": 40, "y1": 25}


def test_sigma_clipping_ignores_a_bright_outlier_that_ruins_the_plain_mean(client):
    arr = np.random.default_rng(1).normal(1.0, 0.01, (64, 64)); arr[30, 30] = 1e6
    iid = put(client, arr)
    s = client.get(f"/api/images/{iid}/region", params={"x0": 0, "y0": 0, "x1": 64, "y1": 64}).json()["statistics"]
    assert s["mean"] > 100 and s["sigma_clipped"]["mean"] == pytest.approx(1.0, abs=0.01)
    assert s["sigma_clipped"]["n_clipped"] >= 1
    whole = client.get(f"/api/images/{iid}/statistics").json()["statistics"]["sigma_clipped"]
    assert whole["mean"] == pytest.approx(1.0, abs=0.01) and whole["n_clipped"] >= 1


@pytest.mark.parametrize("box", [(10, 10, 10, 20), (20, 10, 10, 20), (0, 0, 65, 10), (0, 0, 10, 65), (70, 0, 80, 10)])
def test_bad_regions_are_rejected(client, box):
    iid = put(client, ramp())
    x0, y0, x1, y1 = box
    assert client.get(f"/api/images/{iid}/region", params={"x0": x0, "y0": y0, "x1": x1, "y1": y1}).status_code == 422


def test_region_without_finite_pixels_and_negative_values_are_rejected(client):
    arr = ramp(); arr[0:10, 0:10] = np.nan
    iid = put(client, arr)
    assert client.get(f"/api/images/{iid}/region", params={"x0": 0, "y0": 0, "x1": 10, "y1": 10}).status_code == 422
    assert client.get(f"/api/images/{iid}/region", params={"x0": -1, "y0": 0, "x1": 10, "y1": 10}).status_code == 422
    assert client.get(f"/api/images/{iid}/region", params={"x0": 0, "y0": 0}).status_code == 422
    client.post("/api/auth/register", json={"email": "other.viewer2@example.org", "password": "correct-horse-battery-3"})
    assert client.get(f"/api/images/{iid}/region", params={"x0": 0, "y0": 0, "x1": 10, "y1": 10}).status_code == 404


def test_pixel_neighbourhood_is_oriented_like_the_viewer_with_gaps_for_edges_and_nans(client):
    arr = np.arange(64 * 64, dtype=float).reshape(64, 64); arr[11, 6] = np.nan
    iid = put(client, arr)
    n = client.get(f"/api/images/{iid}/pixel", params={"x": 5, "y": 10}).json()["neighbourhood"]
    assert n["x_range"] == [4, 6] and n["y_range"] == [9, 11] and n["n_finite"] == 8
    assert n["values"][0] == [arr[11, 4], arr[11, 5], None]                 # top row is y = 11; (6, 11) is NaN
    assert n["values"][1][1] == arr[10, 5] and n["values"][2] == [arr[9, 4], arr[9, 5], arr[9, 6]]
    assert n["statistics"]["max"] == pytest.approx(arr[11, 5]) == 709 and n["statistics"]["min"] == pytest.approx(arr[9, 4]) == 580   # NaN excluded
    corner = client.get(f"/api/images/{iid}/pixel", params={"x": 0, "y": 0}).json()["neighbourhood"]
    assert corner["n_finite"] == 4 and corner["values"][2][0] is None and corner["values"][0][2] == arr[1, 1]


# ---- cache --------------------------------------------------------------------------------------------------
def test_repeated_pixel_reads_do_not_reread_the_fits_file(client, monkeypatch):
    iid = put(client, ramp(), name="cache_me.fits")
    calls = []
    real = images_api.fits_io.load_fits
    monkeypatch.setattr(images_api.fits_io, "load_fits", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    for x in range(5):
        assert client.get(f"/api/images/{iid}/pixel", params={"x": x, "y": 3}).status_code == 200
    assert client.get(f"/api/images/{iid}/histogram").status_code == 200
    assert len(calls) == 1
