import numpy as np
import pytest
from scipy.ndimage import shift as ndi_shift
from diskwise_core.multiband import (Beam, beam_from_metadata, common_circular_beam,
    homogenize_to_circular_beam, estimate_translation, apply_translation, compare_aligned)


def test_beam_metadata_conversion():
    b = beam_from_metadata({'beam_major_deg': 2/3600, 'beam_minor_deg': 1/3600, 'beam_pa_deg': 15})
    assert b.major_arcsec == pytest.approx(2)
    assert b.minor_arcsec == pytest.approx(1)
    assert b.pa_deg == 15


def test_common_circular_target():
    target = common_circular_beam([Beam(2, 1), Beam(3, 2)])
    assert target.major_arcsec == target.minor_arcsec == 3


def test_beam_homogenization_blurs_and_preserves_shape():
    image = np.zeros((51, 51), dtype=float); image[25, 25] = 1
    out = homogenize_to_circular_beam(image, Beam(1, 1), Beam(3, 3), 0.5)
    assert out.shape == image.shape
    assert np.nanmax(out) < 1
    assert np.nansum(out) == pytest.approx(1, rel=0.05)


def test_rejects_target_beam_too_small():
    with pytest.raises(ValueError):
        homogenize_to_circular_beam(np.ones((20,20)), Beam(3,2), Beam(2,2), 1)


def test_translation_estimation_and_application():
    rng = np.random.default_rng(4)
    ref = rng.normal(size=(64,64))
    mov = ndi_shift(ref, (3, -4), order=0, mode='wrap')
    dy, dx = estimate_translation(ref, mov)
    assert dy == pytest.approx(-3, abs=0.25)
    assert dx == pytest.approx(4, abs=0.25)
    aligned = apply_translation(mov, (dy, dx))
    stats = compare_aligned(ref, aligned)
    assert stats['valid_pixels'] > 3000


def test_comparison_masks_nonfinite_and_excluded():
    a = np.arange(100, dtype=float).reshape(10,10)
    b = a.copy(); b[0,0] = np.nan
    mask = np.zeros((10,10), bool); mask[1,1] = True
    result = compare_aligned(a,b,mask)
    assert result['valid_pixels'] == 98
    assert result['rms_difference'] == pytest.approx(0)


def test_registration_validates_shapes_and_mask():
    with pytest.raises(ValueError):
        estimate_translation(np.zeros((10,10)), np.zeros((10,11)))
    with pytest.raises(ValueError):
        apply_translation(np.ones((10,10)), (1,2), np.zeros((9,9), bool))
