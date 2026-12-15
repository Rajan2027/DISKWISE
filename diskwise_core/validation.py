"""Robustness checks that take an `embed_fn(images)->(N,D)` so they are model-agnostic."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import rotate


def cosine_similarity_rows(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-12)
    b = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-12)
    return (a * b).sum(axis=1)


def rotation_consistency(embed_fn, images: np.ndarray, angles=(30, 90, 180, 270)) -> dict:
    """Mean cosine similarity between embeddings of original and rotated images.
    1.0 = perfectly rotation-invariant. Reported, not assumed."""
    base = embed_fn(images)
    per_angle = {}
    for ang in angles:
        rot = np.stack([rotate(im, ang, reshape=False, order=1, mode="constant") for im in images])
        sims = cosine_similarity_rows(base, embed_fn(rot))
        per_angle[int(ang)] = {"mean": float(sims.mean()), "min": float(sims.min())}
    return {"per_angle": per_angle, "overall_mean": float(np.mean([v["mean"] for v in per_angle.values()]))}


def perturbation_consistency(embed_fn, images: np.ndarray, perturb, seed: int = 0) -> dict:
    """Generic: noise / brightness / resolution robustness via a `perturb(img, rng)` callable."""
    rng = np.random.default_rng(seed)
    sims = cosine_similarity_rows(embed_fn(images), embed_fn(np.stack([perturb(i, rng) for i in images])))
    return {"mean": float(sims.mean()), "min": float(sims.min())}


def error_stats(errors: np.ndarray) -> dict:
    """Summary of per-image errors. Raises on empty or non-finite input rather than reporting a misleading number."""
    e = np.asarray(errors, dtype=float)
    if e.size == 0 or not np.isfinite(e).all():
        raise ValueError("Reconstruction errors must be a non-empty array of finite values.")
    return {"n": int(e.size), "mean": float(e.mean()), "median": float(np.median(e)), "p90": float(np.percentile(e, 90))}


def heldout_summary(train_errors: np.ndarray, heldout_errors: np.ndarray) -> dict:
    """Compare reconstruction error on data the model was trained from with error on a separate dataset.
    The ratio is a descriptive measure of the generalisation gap. It is not a pass/fail score."""
    train, held = error_stats(train_errors), error_stats(heldout_errors)
    ratio = held["mean"] / train["mean"] if train["mean"] > 0 else None
    return {"train": train, "heldout": held, "mean_ratio": ratio}
