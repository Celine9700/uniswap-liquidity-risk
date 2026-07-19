"""Verify dual and primal bounds independently by enumerating small decisions."""
from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from research.lp_study import account, participation_bounds, trim_pauses


def test_trim_preserves_all_feasible_paths():
    for n in range(2, 13):
        for tail in product([0, 1], repeat=n - 2):
            path = np.array((1, 1) + tail, bool)
            trimmed = trim_pauses(path)
            required = (4 * np.arange(1, n + 1) + 4) // 5
            assert (trimmed >= path).all() and (np.cumsum(trimmed) >= required).all()
            if (np.cumsum(path) >= required).all():
                np.testing.assert_array_equal(path, trimmed)


@pytest.mark.parametrize("seed", [3, 19, 144, 201])
def test_column_generation_brackets_integer_optimum(seed):
    rng = np.random.default_rng(seed)
