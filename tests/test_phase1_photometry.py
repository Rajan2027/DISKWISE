import numpy as np
import pytest
from diskwise_core.photometry import aperture_photometry


def test_uniform_background_zero_net_flux():
    img = np.full((40, 40), 7.0)
    r = aperture_photometry(img, (20, 20), 4, annulus_inner=6, annulus_outer=9, noise_sigma=1)
    assert r['net_flux'] == pytest.approx(0)
    assert r['background_per_pixel'] == pytest.approx(7)
    assert r['valid_aperture_pixels'] > 0


def test_point_source_flux_with_known_background():
    img = np.full((41, 41), 3.0)
    img[20, 20] += 100
    r = aperture_photometry(img, (20, 20), 1.5, annulus_inner=4, annulus_outer=7, noise_sigma=2)
    assert r['net_flux'] == pytest.approx(100)
    assert r['background_method'] == 'annulus_median'
    assert r['flux_uncertainty'] > 0


def test_mask_and_invalid_pixels_excluded():
    img = np.ones((30, 30))
    img[15, 15] = 9
    img[15, 16] = np.nan
    mask = np.zeros_like(img, dtype=bool); mask[15, 15] = True
    r = aperture_photometry(img, (15, 15), 2, mask=mask, annulus_inner=4, annulus_outer=6, noise_sigma=1)
    assert r['masked_aperture_pixels'] >= 2
    assert r['net_flux'] == pytest.approx(0)


def test_ellipse_and_gain():
    img = np.zeros((40, 40)); img[20, 20] = 10
    r = aperture_photometry(img, (20, 20), 3, radius_y=2, angle_deg=30, background=0, noise_sigma=1, gain=2)
    assert r['aperture_shape'] == 'ellipse'
    assert r['net_flux'] == pytest.approx(10)
    assert r['flux_uncertainty'] > 0


def test_invalid_parameters_and_shapes():
    with pytest.raises(ValueError): aperture_photometry(np.ones((10,)), (2, 2), 2)
    with pytest.raises(ValueError): aperture_photometry(np.ones((10, 10)), (5, 5), 2, annulus_inner=4)
    with pytest.raises(ValueError): aperture_photometry(np.ones((10, 10)), (5, 5), -1)
    with pytest.raises(ValueError): aperture_photometry(np.ones((10, 10)), (5, 5), 2, gain=0)


def test_mask_shape_and_annulus_empty():
    img = np.ones((20, 20))
    with pytest.raises(ValueError): aperture_photometry(img, (10, 10), 2, mask=np.ones((2, 2)))
    with pytest.raises(ValueError): aperture_photometry(img, (10, 10), 2, annulus_inner=3, annulus_outer=4, mask=np.ones_like(img, bool))
