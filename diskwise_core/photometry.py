"""Mask-aware aperture photometry for 2-D astronomical images.

Measurements are in the image's native pixel units unless optional beam metadata
is supplied and a conversion is explicitly requested. This module never edits input arrays.
"""
from __future__ import annotations

import math
import numpy as np


def _validate_image(image):
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2:
        raise ValueError("image must be a 2-D array")
    if not np.isfinite(a).any():
        raise ValueError("image contains no finite pixels")
    return a


def _ellipse_mask(shape, center, radius, *, radius_y=None, angle_deg=0.0):
    cy, cx = map(float, center)
    rx = float(radius)
    ry = float(radius if radius_y is None else radius_y)
    if rx <= 0 or ry <= 0 or not np.isfinite([cy, cx, rx, ry, angle_deg]).all():
        raise ValueError("center/radii/angle must be finite and radii positive")
    yy, xx = np.indices(shape, dtype=np.float64)
    theta = np.deg2rad(float(angle_deg))
    dx, dy = xx-cx, yy-cy
    u = dx*np.cos(theta) + dy*np.sin(theta)
    v = -dx*np.sin(theta) + dy*np.cos(theta)
    return (u/rx)**2 + (v/ry)**2 <= 1.0


def aperture_photometry(image, center, radius, *, radius_y=None, angle_deg=0.0,
                       annulus_inner=None, annulus_outer=None, mask=None,
                       background=None, noise_sigma=None, gain=None):
    """Measure aperture sum and uncertainty.

    Args:
        center: (y, x) pixel coordinates.
        radius: aperture x radius in pixels; optional radius_y for ellipse.
        annulus_inner/outer: background annulus radii (circular), both required.
        mask: bool exclusion mask (True means excluded), combined with non-finite.
        background: optional fixed background per pixel; otherwise median annulus.
        noise_sigma: optional per-pixel RMS noise (native units). If omitted,
            robust MAD noise is estimated from the annulus, or valid image pixels.
        gain: optional electrons per native intensity unit; used for Poisson term.

    Returns a dictionary of scalar diagnostics. Aperture is pixelized, not fractional.
    """
    a = _validate_image(image)
    invalid = ~np.isfinite(a)
    if mask is not None:
        m = np.asarray(mask, dtype=bool)
        if m.shape != a.shape:
            raise ValueError("mask shape must match image")
        invalid |= m
    ap = _ellipse_mask(a.shape, center, radius, radius_y=radius_y, angle_deg=angle_deg)
    ap_valid = ap & ~invalid
    n_ap = int(ap_valid.sum())
    if n_ap == 0:
        raise ValueError("aperture contains no valid pixels")

    ann = None
    ann_valid = None
    if (annulus_inner is None) != (annulus_outer is None):
        raise ValueError("annulus_inner and annulus_outer must be supplied together")
    if annulus_inner is not None:
        if float(annulus_inner) <= 0 or float(annulus_outer) <= float(annulus_inner):
            raise ValueError("annulus radii must satisfy 0 < inner < outer")
        ann = _ellipse_mask(a.shape, center, annulus_outer) & ~_ellipse_mask(a.shape, center, annulus_inner)
        ann_valid = ann & ~invalid
        if not ann_valid.any():
            raise ValueError("background annulus contains no valid pixels")
        ann_values = a[ann_valid]
        ann_median = float(np.median(ann_values))
        ann_mad = float(np.median(np.abs(ann_values-ann_median)))
        ann_noise = 1.4826*ann_mad
    else:
        ann_median = None
        ann_noise = None

    if background is None:
        if ann_median is None:
            bg = float(np.median(a[~invalid]))
            bg_method = "global_median"
        else:
            bg = ann_median
            bg_method = "annulus_median"
    else:
        bg = float(background)
        if not np.isfinite(bg):
            raise ValueError("background must be finite")
        bg_method = "provided"

    values = a[ap_valid]
    raw_sum = float(values.sum())
    net_flux = float(np.sum(values-bg))
    n_ann = int(ann_valid.sum()) if ann_valid is not None else 0
    if noise_sigma is None:
        if ann_noise is not None:
            sigma = ann_noise
            noise_method = "annulus_mad"
        else:
            f = a[~invalid]
            med = np.median(f)
            sigma = float(1.4826*np.median(np.abs(f-med)))
            noise_method = "global_mad"
    else:
        sigma = float(noise_sigma)
        if not np.isfinite(sigma) or sigma < 0:
            raise ValueError("noise_sigma must be finite and nonnegative")
        noise_method = "provided"

    # Background-estimation variance: noise / sqrt(N_ann) added to aperture variance.
    bg_variance = (sigma**2/n_ann) if n_ann > 0 else 0.0
    variance = n_ap*sigma**2 + n_ap**2*bg_variance
    if gain is not None:
        g = float(gain)
        if not np.isfinite(g) or g <= 0:
            raise ValueError("gain must be finite and positive")
        # Poisson contribution based on nonnegative source signal above background.
        variance += max(net_flux, 0.0)/g
    uncertainty = math.sqrt(max(variance, 0.0))
    return {
        "center_yx": [float(center[0]), float(center[1])],
        "aperture_shape": "ellipse" if radius_y is not None else "circle",
        "radius_x_pixels": float(radius), "radius_y_pixels": float(radius if radius_y is None else radius_y),
        "angle_deg": float(angle_deg), "aperture_pixels": int(ap.sum()),
        "valid_aperture_pixels": n_ap, "masked_aperture_pixels": int(ap.sum()-n_ap),
        "raw_sum": raw_sum, "background_per_pixel": bg,
        "background_method": bg_method, "net_flux": net_flux,
        "background_annulus_pixels": n_ann, "noise_sigma": float(sigma),
        "noise_method": noise_method, "flux_uncertainty": float(uncertainty),
        "snr": float(net_flux/uncertainty) if uncertainty > 0 else None,
        "flux_unit": "native pixel-value sum; no unit conversion performed",
    }
