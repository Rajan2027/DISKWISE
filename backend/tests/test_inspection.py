"""Read-only inspection endpoints: FITS header + WCS, pixel statistics, pixel readout, quality diagnostics."""
import io

import numpy as np
import pytest
from astropy.io import fits

from .conftest import fits_bytes
from .test_api import mk, up

SKY = dict(CTYPE1="RA---SIN", CTYPE2="DEC--SIN", CRPIX1=32.5, CRPIX2=32.5, CRVAL1=245.0, CRVAL2=-24.0,
           CDELT1=-2.7777778e-6, CDELT2=2.7777778e-6, CUNIT1="deg", CUNIT2="deg", BUNIT="Jy/beam")


def stored(client, data=None, name="a.fits"):
    ds = mk(client)
    result = up(client, ds, [(name, data or fits_bytes(shape=(64, 64), **SKY))]).json()["results"][0]
    assert result["status"] == "stored", result
    return result["image_id"]


def test_header_lists_cards_and_describes_the_sky_coordinates(client):
    image_id = stored(client)
    body = client.get(f"/api/images/{image_id}/header").json()
    cards = {c["key"]: c for c in body["header"]}
    assert cards["BUNIT"]["value"] == "Jy/beam" and "SIMPLE" in cards
    assert body["wcs"]["available"] is True and body["wcs"]["ctype"] == ["RA---SIN", "DEC--SIN"]
    assert body["wcs"]["cunit"] == ["deg", "deg"]                      # regression: this used to be swallowed as "unavailable"


def test_header_without_celestial_keywords_reports_no_wcs(client):
    image_id = stored(client, fits_bytes(shape=(64, 64), BUNIT="Jy/beam"))
    assert client.get(f"/api/images/{image_id}/header").json()["wcs"] == {"available": False}


def test_header_truncates_very_long_values(client):
    image_id = stored(client, fits_bytes(shape=(64, 64), BUNIT="Jy/beam"))
    cards = client.get(f"/api/images/{image_id}/header").json()["header"]
    assert all(len(c["value"]) <= 501 for c in cards)


def test_statistics_match_the_stored_pixels(client):
    data = fits_bytes(shape=(64, 64), **SKY)
    image_id = stored(client, data)
    body = client.get(f"/api/images/{image_id}/statistics").json()
    pixels = fits.open(io.BytesIO(data))[0].data.astype(np.float64)
    s = body["statistics"]
    assert s["shape"] == [64, 64] and s["finite_fraction"] == 1.0
    assert s["min"] == pytest.approx(pixels.min(), rel=1e-6) and s["max"] == pytest.approx(pixels.max(), rel=1e-6)
    assert s["median"] == pytest.approx(np.median(pixels), rel=1e-6)
    assert body["metadata"]["bunit"] == "Jy/beam"


def test_pixel_returns_the_value_unit_and_sky_position(client):
    data = fits_bytes(shape=(64, 64), **SKY)
    image_id = stored(client, data)
    expected = float(fits.open(io.BytesIO(data))[0].data[20, 40])      # row (y) 20, column (x) 40
    body = client.get(f"/api/images/{image_id}/pixel", params={"x": 40, "y": 20}).json()
    assert body["value"] == pytest.approx(expected, rel=1e-6) and body["unit"] == "Jy/beam"
    assert body["world"]["ra_deg"] == pytest.approx(245.0, abs=1e-3) and body["world"]["dec_deg"] == pytest.approx(-24.0, abs=1e-3)


def test_pixel_without_wcs_has_no_world_position(client):
    image_id = stored(client, fits_bytes(shape=(64, 64), BUNIT="Jy/beam"))
    assert client.get(f"/api/images/{image_id}/pixel", params={"x": 1, "y": 1}).json()["world"] is None


@pytest.mark.parametrize("x, y", [(64, 0), (0, 64), (999, 999)])
def test_pixel_outside_the_image_is_rejected(client, x, y):
    image_id = stored(client)
    r = client.get(f"/api/images/{image_id}/pixel", params={"x": x, "y": y})
    assert r.status_code == 422 and "outside" in r.json()["detail"]


def test_pixel_negative_or_missing_coordinates_are_rejected(client):
    image_id = stored(client)
    assert client.get(f"/api/images/{image_id}/pixel", params={"x": -1, "y": 0}).status_code == 422
    assert client.get(f"/api/images/{image_id}/pixel", params={"x": 1}).status_code == 422


def test_quality_reports_noise_background_and_a_user_supplied_saturation_level(client):
    image_id = stored(client)
    base = client.get(f"/api/images/{image_id}/quality").json()["diagnostics"]
    assert base["shape"] == [64, 64] and base["saturation_threshold"] is None and "noise" in base and "background" in base
    saturated = client.get(f"/api/images/{image_id}/quality", params={"saturation": 0.5}).json()["diagnostics"]
    assert saturated["saturation_threshold"] == 0.5 and saturated["masked_pixels"] >= base["masked_pixels"]


def test_other_researchers_cannot_inspect_someone_elses_image(client):
    image_id = stored(client)
    client.post("/api/auth/logout")
    assert client.post("/api/auth/register", json={"email": "other@example.org", "password": "correct-horse-battery-2"}).status_code == 201
    for path, params in (("header", {}), ("statistics", {}), ("pixel", {"x": 1, "y": 1}), ("quality", {})):
        assert client.get(f"/api/images/{image_id}/{path}", params=params).status_code == 404, path
