"""Group-aware splitting so related simulations never straddle train/test."""
from __future__ import annotations

import numpy as np
try:                                    # `regex` supports per-match timeouts; stdlib `re` does not
    import regex as _re
    _HAS_TIMEOUT = True
except ImportError:                     # pragma: no cover - fallback keeps the core importable
    import re as _re
    _HAS_TIMEOUT = False
from sklearn.model_selection import GroupShuffleSplit

DEFAULT_PATTERN = r"^(planet\d+)_"   # ASSUMPTION: prefix identifies the source; confirm with data owner.


REGEX_TIMEOUT_SECONDS = 1.0
MAX_PATTERN_LENGTH = 200


def compile_pattern(pattern: str):
    """Compile a user-supplied grouping regex; raises ValueError for anything unusable."""
    if not isinstance(pattern, str) or not pattern or len(pattern) > MAX_PATTERN_LENGTH:
        raise ValueError(f"Group pattern must be 1-{MAX_PATTERN_LENGTH} characters.")
    try:
        rx = _re.compile(pattern)
    except _re.error as exc:
        raise ValueError(f"Invalid regex: {exc}") from exc
    if rx.groups < 1:
        raise ValueError("Group pattern needs one capturing group that identifies the source, e.g. ^(planet\\d+)_")
    return rx


def _match(rx, name: str):
    try:
        return rx.match(name, timeout=REGEX_TIMEOUT_SECONDS) if _HAS_TIMEOUT else rx.match(name)
    except TimeoutError as exc:
        raise ValueError("Group pattern took too long to evaluate (possible catastrophic backtracking).") from exc


def group_keys(names, pattern: str = DEFAULT_PATTERN):
    """Return source-group identifiers, failing closed on unmatched filenames.

    Treating every unmatched filename as its own group silently disables
    leakage protection for sibling observations. Callers must provide a
    pattern that identifies the source for every item in a held-out split.
    """
    rx = compile_pattern(pattern)
    keys, unmatched = [], []
    for name in names:
        match = _match(rx, str(name))
        if match is None:
            unmatched.append(str(name))
        else:
            keys.append(match.group(1))
    if unmatched:
        sample = ", ".join(unmatched[:3])
        raise ValueError(f"Group pattern did not match {len(unmatched)} filename(s): {sample}. Configure a dataset-appropriate grouping pattern before validation.")
    return keys


def group_split(names, test_fraction: float = 0.2, seed: int = 42, pattern: str = DEFAULT_PATTERN):
    """Return (train_idx, test_idx); guarantees no group appears in both."""
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be strictly between 0 and 1.")
    groups = np.array(group_keys(names, pattern))
    if len(set(groups)) < 2:
        raise ValueError("Need at least two groups to split.")
    gss = GroupShuffleSplit(n_splits=1, test_size=test_fraction, random_state=seed)
    tr, te = next(gss.split(np.zeros(len(groups)), groups=groups))
    assert not (set(groups[tr]) & set(groups[te]))
    return tr, te
