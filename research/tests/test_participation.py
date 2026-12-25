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
    n = 12
    d = SimpleNamespace(result=rng.normal(-1, 3, n), switch_usd=rng.uniform(.1, 1, n),
                        eth=rng.uniform(240, 260, n), price=rng.uniform(1700, 2200, n))
    choices = [np.array((1, 1) + tail, bool) for tail in product((0, 1), repeat=n - 2)]
    feasible = [x for x in choices if (5 * np.cumsum(x) >= 4 * np.arange(1, n + 1)).all()]
    optimum = max(account(d, x, .0001)["net"] for x in feasible)
    unrestricted = max(account(d, x, .0001)["net"] for x in choices)
    for rounds in [1, 20]:
        b = participation_bounds(d, 2, .0001, rounds)
        assert b["feasible_hindsight_usd"] <= optimum + 1e-7
        assert optimum <= b["upper_usd"] + 1e-7 <= unrestricted + 1e-6
        assert b["mixture_gap_usd"] >= -1e-7


def test_negative_upper_bound_when_each_active_block_loses_one():
    d = SimpleNamespace(result=-np.ones(10), switch_usd=np.zeros(10),
                        eth=np.zeros(10), price=np.ones(10))
    b = participation_bounds(d, 2, .0001)
    assert b["upper_usd"] == pytest.approx(-8)
    assert b["feasible_hindsight_usd"] == pytest.approx(-8)
