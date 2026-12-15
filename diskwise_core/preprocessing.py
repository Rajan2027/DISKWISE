"""Preprocessing with explicit, recorded parameters. Originals are never changed.

Two presets:
  legacy_config()           reproduces the notebook's *intent* (ZScale, Gaussian
                            background subtraction, per-image max renorm). Resizing
                            uses scipy, so it is close to, not bit-identical with,
                            the notebook's torch bilinear resize.
  flux_preserving_config()  no clipping, no background subtraction, one scalar
                            division by the image peak, antialiased downsampling.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from astropy.visualization import ZScaleInterval
from scipy.ndimage import gaussian_filter, zoom


@dataclass(frozen=True)
class PreprocessConfig:
    target_size: int = 128
    normalization: str = "zscale"      # zscale | percentile | minmax | peak
    zscale_contrast: float = 0.25
    background: str = "gaussian"       # gaussian | none
    bg_sigma_frac: float = 0.25        # sigma = target_size * frac (notebook: size // 4)
    bg_weight: float = 0.5
    antialias: bool = False
    # "resize_first": resize, then subtract background on the target grid (original DiskWise behaviour).
    # "background_first": subtract background on the full-resolution image, then resize (notebook order, PDF p.8).
    order: str = "resize_first"


def legacy_config(size: int = 128) -> PreprocessConfig:
    return PreprocessConfig(target_size=size)


def notebook_config(size: int = 128) -> PreprocessConfig:
    """Notebook order (PDF p.8): ZScale -> Gaussian background (sigma = size//4 pixels of the ORIGINAL grid)
    -> renormalise -> bilinear resize without antialiasing."""
    return PreprocessConfig(target_size=size, order="background_first")


def flux_preserving_config(size: int = 128) -> PreprocessConfig:
    return PreprocessConfig(target_size=size, normalization="peak", background="none", antialias=True)


PRESETS = {"legacy": legacy_config, "notebook": notebook_config, "flux_preserving": flux_preserving_config}


def config_for_preset(name: str, size: int = 128) -> PreprocessConfig:
    """Single lookup for every caller; unknown names raise instead of silently falling back."""
    try:
        return PRESETS[name](size)
    except KeyError:
        raise ValueError(f"Unknown preprocessing preset: {name!r} (expected one of {sorted(PRESETS)})") from None


@dataclass
class PreprocessResult:
    image: np.ndarray
    params: dict
    scale_factor: float | None        # raw-units divisor for 'peak' mode, else None
    warnings: list = field(default_factory=list)


def resize_image(img: np.ndarray, size: int, antialias: bool) -> np.ndarray:
    h, w = img.shape
    if (h, w) == (size, size):
        return img.copy()
    if antialias:
        img = gaussian_filter(img, sigma=0.5 * max(h, w) / size)
    out = zoom(img, (size / h, size / w), order=1, grid_mode=True, mode="nearest")
    return out.astype(np.float32)


def preprocess(raw: np.ndarray, cfg: PreprocessConfig | None = None) -> PreprocessResult:
    cfg = cfg or legacy_config()
    warns: list[str] = []
    img = np.nan_to_num(raw.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    scale = None

    if cfg.normalization == "zscale":
        vmin, vmax = ZScaleInterval(contrast=cfg.zscale_contrast).get_limits(img)
    elif cfg.normalization == "percentile":
        vmin, vmax = np.percentile(img, [1, 99])
    elif cfg.normalization == "minmax":
        vmin, vmax = float(img.min()), float(img.max())
    elif cfg.normalization == "peak":
        vmin, vmax = 0.0, float(img.max())
        scale = vmax
    else:
        raise ValueError(f"Unknown normalization: {cfg.normalization}")

    if vmax <= vmin:
        warns.append("Image is constant after normalization; output is all zeros.")
        out = np.zeros((cfg.target_size, cfg.target_size), np.float32)
        return PreprocessResult(out, asdict(cfg), scale, warns)

    if cfg.normalization != "peak":
        clipped = float(np.mean((img < vmin) | (img > vmax)))
        if clipped > 0.05:
            warns.append(f"{100 * clipped:.1f}% of pixels clipped by {cfg.normalization}; "
                         "absolute flux is not preserved.")
    img = (np.clip(img, vmin, vmax) - vmin) / (vmax - vmin)

    if cfg.order not in ("resize_first", "background_first"):
        raise ValueError(f"Unknown order: {cfg.order}")
    if cfg.background not in ("gaussian", "none"):
        raise ValueError(f"Unknown background: {cfg.background}")

    def subtract_background(a: np.ndarray, sigma: float) -> np.ndarray:
        bg = gaussian_filter(a, sigma=sigma)
        a = np.clip(a - bg * cfg.bg_weight, 0, None)
        return a / a.max() if a.max() > 0 else a

    if cfg.order == "background_first":
        # sigma in pixels of the original image, as in the notebook (target_size // 4).
        if cfg.background == "gaussian":
            img = subtract_background(img, int(cfg.target_size * cfg.bg_sigma_frac))
        img = resize_image(img, cfg.target_size, cfg.antialias)
    else:
        img = resize_image(img, cfg.target_size, cfg.antialias)
        if cfg.background == "gaussian":
            img = subtract_background(img, cfg.target_size * cfg.bg_sigma_frac)

    return PreprocessResult(img.astype(np.float32), asdict(cfg), scale, warns)
