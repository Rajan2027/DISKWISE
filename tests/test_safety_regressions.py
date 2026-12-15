"""Small regression tests for scientific edge cases that must fail safely."""
import numpy as np
import pytest

from diskwise_core import morphology, splits


def test_zero_signal_centroid_and_radial_profile_are_finite():
    image = np.zeros((32, 48), dtype=np.float32)
    cy, cx, warnings = morphology.estimate_center(image)
    assert (cy, cx) == (15.5, 23.5)
    assert warnings
    profile = morphology.radial_profile(image, n_bins=12)
    assert profile["center_yx"] == (15.5, 23.5)
    assert np.isfinite(profile["profile"]).all()


def test_morphology_rejects_non_2d_arrays():
    with pytest.raises(ValueError, match="2D image"):
        morphology.estimate_center(np.zeros((2, 3, 4)))


def test_group_split_fails_closed_when_source_pattern_does_not_match():
    names = ["planet1_001.fits", "disk_a_001.fits", "disk_a_002.fits"]
    with pytest.raises(ValueError, match="did not match"):
        splits.group_split(names, test_fraction=0.25)


def test_group_split_guarantees_disjoint_source_groups():
    names = [f"planet{group}_{index:04d}.fits" for group in range(12) for index in range(3)]
    train, test = splits.group_split(names, test_fraction=0.25, seed=17)
    groups = np.asarray(splits.group_keys(names))
    assert set(groups[train]).isdisjoint(set(groups[test]))
