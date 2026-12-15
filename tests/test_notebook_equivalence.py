"""Locks diskwise_core.preprocessing to the ALMA notebook (PDF p.7-8) and guards the legacy default."""
import numpy as np
import pytest
from astropy.visualization import ZScaleInterval
from scipy.ndimage import gaussian_filter

from diskwise_core.preprocessing import legacy_config, notebook_config, preprocess


def _torch_bilinear(img, size):
    """numpy form of F.interpolate(mode='bilinear', align_corners=False), no antialias (notebook p.8)."""
    h, w = img.shape

    def idx(n_in, n_out):
        src = np.maximum((np.arange(n_out) + 0.5) * (n_in / n_out) - 0.5, 0)
        i0 = np.floor(src).astype(int)
        return i0, np.minimum(i0 + 1, n_in - 1), src - i0

    y0, y1, fy = idx(h, size)
    x0, x1, fx = idx(w, size)
    top = img[np.ix_(y0, x0)] * (1 - fx) + img[np.ix_(y0, x1)] * fx
    bot = img[np.ix_(y1, x0)] * (1 - fx) + img[np.ix_(y1, x1)] * fx
    return (top * (1 - fy)[:, None] + bot * fy[:, None]).astype(np.float32)


def notebook_reference(raw, target_size=128):
    """Transcription of the notebook's normalize_image('zscale') + preprocess_image."""
    img = np.nan_to_num(raw.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    vmin, vmax = ZScaleInterval(contrast=0.25).get_limits(img)
    img = (np.clip(img, vmin, vmax) - vmin) / (vmax - vmin)
    bg = gaussian_filter(img, sigma=target_size // 4)
    img = np.clip(img - bg * 0.5, 0, None)
    if img.max() > 0:
        img /= img.max()
    return _torch_bilinear(img, target_size)


def _disk(n=600, seed=0, inc=0.8):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:n, :n] - n / 2 + 0.5
    r = np.hypot(x, y / np.cos(inc)) / (n / 2)
    img = np.exp(-0.5 * ((r - 0.3) / 0.05) ** 2) + 0.5 * np.exp(-r / 0.3)
    img *= 1 - 0.8 * np.exp(-0.5 * ((r - 0.2) / 0.02) ** 2)
    return (img + rng.normal(0, 0.01, img.shape)).astype(np.float32)


@pytest.mark.parametrize("seed,inc", [(0, 0.0), (1, 0.8), (2, 1.1)])
def test_notebook_config_matches_notebook_reference(seed, inc):
    raw = _disk(seed=seed, inc=inc)
    got = preprocess(raw, notebook_config(128)).image
    np.testing.assert_allclose(got, notebook_reference(raw), atol=1e-5)


def test_notebook_config_handles_nan_like_notebook():
    raw = _disk()
    raw[10:20, 10:20] = np.nan
    np.testing.assert_allclose(preprocess(raw, notebook_config(128)).image, notebook_reference(raw), atol=1e-5)


def _original_legacy(raw, size=128):
    """Frozen copy of DiskWise's behaviour before the notebook preset existed (resize, then background)."""
    from scipy.ndimage import zoom
    img = np.nan_to_num(raw.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    vmin, vmax = ZScaleInterval(contrast=0.25).get_limits(img)
    img = (np.clip(img, vmin, vmax) - vmin) / (vmax - vmin)
    h, w = img.shape
    img = zoom(img, (size / h, size / w), order=1, grid_mode=True, mode="nearest").astype(np.float32)
    bg = gaussian_filter(img, sigma=size * 0.25)
    img = np.clip(img - bg * 0.5, 0, None)
    if img.max() > 0:
        img = img / img.max()
    return img.astype(np.float32)


def test_legacy_default_unchanged_and_differs_from_notebook():
    """Regression: the default preset keeps its old behaviour (resize first) and is *not* the notebook order."""
    raw = _disk(seed=3)
    new = preprocess(raw, legacy_config(128)).image
    np.testing.assert_allclose(new, _original_legacy(raw), rtol=0, atol=1e-6)
    assert np.abs(new - notebook_reference(raw)).max() > 0.05


def test_old_stored_configs_still_load():
    from dataclasses import fields
    from diskwise_core.preprocessing import PreprocessConfig
    stored = {"target_size": 128, "normalization": "zscale", "zscale_contrast": 0.25, "background": "gaussian",
              "bg_sigma_frac": 0.25, "bg_weight": 0.5, "antialias": False}      # no "order" key (pre-patch DB rows)
    cfg = PreprocessConfig(**{k: v for k, v in stored.items() if k in {f.name for f in fields(PreprocessConfig)}})
    assert cfg.order == "resize_first"


def test_unknown_order_rejected():
    from diskwise_core.preprocessing import PreprocessConfig
    with pytest.raises(ValueError):
        preprocess(_disk(), PreprocessConfig(order="sideways"))


def test_preset_lookup():
    from diskwise_core.preprocessing import config_for_preset
    assert config_for_preset("notebook", 128).order == "background_first"
    assert config_for_preset("legacy", 128).order == "resize_first"
    assert config_for_preset("flux_preserving", 64).normalization == "peak"
    with pytest.raises(ValueError):
        config_for_preset("typo")
