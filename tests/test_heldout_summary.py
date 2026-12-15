import numpy as np
import pytest

from diskwise_core import validation


def test_heldout_summary_reports_both_sides_and_the_ratio():
    out = validation.heldout_summary(np.array([0.01, 0.02, 0.03]), np.array([0.02, 0.04, 0.06]))
    assert out["train"]["mean"] == pytest.approx(0.02) and out["heldout"]["mean"] == pytest.approx(0.04)
    assert out["mean_ratio"] == pytest.approx(2.0)
    assert out["train"]["n"] == 3 and set(out["heldout"]) == {"n", "mean", "median", "p90"}


def test_heldout_summary_ratio_is_none_when_training_error_is_zero():
    assert validation.heldout_summary(np.zeros(3), np.ones(3))["mean_ratio"] is None


@pytest.mark.parametrize("bad", [np.array([]), np.array([0.1, np.nan]), np.array([np.inf, 0.1])])
def test_error_stats_rejects_empty_or_non_finite(bad):
    with pytest.raises(ValueError):
        validation.error_stats(bad)
