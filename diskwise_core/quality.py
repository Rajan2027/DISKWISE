"""Read-only astronomical image quality diagnostics and mask utilities."""
from __future__ import annotations
import numpy as np


def make_mask(image, *, saturation=None, sigma_clip=6.0, exclude=None):
    """Return bool mask (True means excluded), combining invalid, saturation,
    robust extreme-outlier and user-provided exclusion pixels.
    """
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2:
        raise ValueError("image must be a 2-D array")
    mask = ~np.isfinite(a)
    finite = a[~mask]
    if finite.size:
        med = np.median(finite)
        mad = np.median(np.abs(finite-med))
        sigma = 1.4826 * mad
        if sigma > 0 and sigma_clip is not None:
            mask |= np.isfinite(a) & (np.abs(a-med) > float(sigma_clip)*sigma)
    if saturation is not None:
        mask |= np.isfinite(a) & (a >= float(saturation))
    if exclude is not None:
        ex = np.asarray(exclude, dtype=bool)
        if ex.shape != a.shape: raise ValueError("exclude mask shape must match image")
        mask |= ex
    return mask


def robust_noise(image, mask=None):
    """Robust noise estimate via 1.4826*MAD; masked pixels are excluded."""
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2: raise ValueError("image must be 2-D")
    bad = ~np.isfinite(a)
    if mask is not None:
        m = np.asarray(mask, dtype=bool)
        if m.shape != a.shape: raise ValueError("mask shape must match image")
        bad |= m
    f = a[~bad]
    if not f.size: raise ValueError("no valid pixels available")
    med = np.median(f)
    return {"median": float(med), "mad": float(np.median(np.abs(f-med))),
            "noise_sigma": float(1.4826*np.median(np.abs(f-med))), "valid_pixels": int(f.size)}


def estimate_background(image, mask=None, box_size=32):
    """Estimate a global robust background and return a constant background map.
    A constant estimator is intentionally conservative; spatial modeling is a later step.
    """
    if box_size < 4: raise ValueError("box_size must be >= 4")
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2: raise ValueError("image must be 2-D")
    bad = ~np.isfinite(a)
    if mask is not None:
        m = np.asarray(mask, dtype=bool)
        if m.shape != a.shape: raise ValueError("mask shape must match image")
        bad |= m
    f = a[~bad]
    if not f.size: raise ValueError("no valid pixels available")
    value = float(np.median(f))
    return {"background": value, "map": np.full(a.shape, value, dtype=np.float32),
            "method": "global_median", "valid_pixels": int(f.size)}


def quality_summary(image, mask=None, saturation=None):
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2: raise ValueError("image must be 2-D")
    m = make_mask(a, saturation=saturation, exclude=mask, sigma_clip=None)
    stats = robust_noise(a, m)
    bg = estimate_background(a, m)
    return {"shape": list(a.shape), "masked_pixels": int(m.sum()),
            "masked_fraction": float(m.mean()), "noise": stats,
            "background": {k:v for k,v in bg.items() if k != "map"},
            "saturation_threshold": saturation}
