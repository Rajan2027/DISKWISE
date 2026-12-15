"""Torch-free, parameter-explicit augmentation for inspection and previews.

Training uses diskwise_core.augmentation (torch). Both implement the same five operations, but
interpolation at rotated edges differs slightly, so previews are illustrative, not bit-identical."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import rotate


def augment(img: np.ndarray, angle: float = 0.0, hflip: bool = False, vflip: bool = False,
            noise_sigma: float = 0.0, brightness: float = 1.0, seed: int = 0) -> np.ndarray:
    out = img.astype(np.float32)
    if angle % 360:
        out = rotate(out, angle, reshape=False, order=1, mode="constant", cval=0.0)
    if hflip:
        out = out[:, ::-1]
    if vflip:
        out = out[::-1, :]
    if noise_sigma > 0:
        out = out + np.random.default_rng(seed).normal(0, noise_sigma, out.shape).astype(np.float32)
    return np.clip(out * brightness, 0, 1).astype(np.float32)
