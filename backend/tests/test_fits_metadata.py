import pytest

from diskwise_core.fits_io import extract_metadata


def test_pixel_scale_from_cdelt():
    header = {
        "CDELT1": -0.0002777778,
        "CDELT2": 0.0002777778,
        "CUNIT1": "deg",
        "CUNIT2": "deg",
    }
    md, _ = extract_metadata(header)
    assert md["pixel_scale_arcsec"] == pytest.approx(1.0, rel=1e-4)


def test_pixel_scale_from_cd_matrix():
    header = {
        "CD1_1": -0.0002777778,
        "CD1_2": 0.0,
        "CD2_1": 0.0,
        "CD2_2": 0.0002777778,
        "CUNIT1": "deg",
        "CUNIT2": "deg",
    }
    md, _ = extract_metadata(header)
    assert md["pixel_scale_arcsec"] == pytest.approx(1.0, rel=1e-4)


def test_valid_beam_metadata():
    header = {
        "BMAJ": 0.001,
        "BMIN": 0.0005,
        "BPA": 45.0,
        "RESTFRQ": 230e9,
        "BUNIT": "Jy/beam",
        "CDELT2": 0.0002777778,
    }
    md, warns = extract_metadata(header)
    assert md["beam_major_deg"] == pytest.approx(0.001)
    assert md["beam_minor_deg"] == pytest.approx(0.0005)
    assert md["beam_pa_deg"] == pytest.approx(45.0)
    assert md["wavelength_um"] == pytest.approx(1303.445, rel=1e-3)
    assert not any("beam" in w.lower() for w in warns)


def test_missing_wavelength_remains_none():
    md, warns = extract_metadata({})
    assert md["wavelength_um"] is None
    assert any("wavelength" in w.lower() for w in warns)


def test_incomplete_beam_is_reported():
    header = {"BMAJ": 0.001}
    md, warns = extract_metadata(header)
    assert md["beam_major_deg"] == pytest.approx(0.001)
    assert md["beam_minor_deg"] is None
    assert any("beam" in w.lower() for w in warns)


def test_cd_matrix_with_rotation_uses_determinant_not_a_single_element():
    import math
    t, scale = math.radians(30), 0.0002777778             # a 1-arcsec pixel grid rotated by 30 degrees
    header = {"CD1_1": -scale * math.cos(t), "CD1_2": scale * math.sin(t), "CD2_1": scale * math.sin(t), "CD2_2": scale * math.cos(t), "CUNIT2": "deg"}
    md, _ = extract_metadata(header)
    assert md["pixel_scale_arcsec"] == pytest.approx(1.0, rel=1e-4)


def test_cd_matrix_takes_precedence_over_cdelt_and_respects_units():
    md, _ = extract_metadata({"CD1_1": -1.0, "CD1_2": 0.0, "CD2_1": 0.0, "CD2_2": 1.0, "CUNIT1": "arcsec", "CUNIT2": "arcsec", "CDELT2": 99.0})
    assert md["pixel_scale_arcsec"] == pytest.approx(1.0)


def test_unusable_pixel_scale_is_none_not_a_guess():
    for header in ({"CD1_1": 0.0, "CD1_2": 0.0, "CD2_1": 0.0, "CD2_2": 0.0},      # singular matrix
                   {"CD1_1": "x", "CD1_2": 0, "CD2_1": 0, "CD2_2": 1},              # not numeric
                   {"CDELT2": 0.0003, "CUNIT2": "parsec"},                           # unknown unit
                   {"CD1_1": 1e-4}):                                                 # incomplete matrix, no CDELT
        md, warns = extract_metadata(header)
        assert md["pixel_scale_arcsec"] is None
        assert any("pixel_scale_arcsec" in w for w in warns)


def test_beam_without_position_angle_is_reported_but_complete_beam_is_not():
    _, partial = extract_metadata({"BMAJ": 0.001, "BMIN": 0.0005})
    assert any("BPA" in w and "Incomplete beam" in w for w in partial)
    _, complete = extract_metadata({"BMAJ": 0.001, "BMIN": 0.0005, "BPA": 10.0})
    assert not any("beam" in w.lower() for w in complete)
    _, none = extract_metadata({})
    assert sum("beam" in w.lower() for w in none) == 1                                 # "missing", not also "incomplete"
