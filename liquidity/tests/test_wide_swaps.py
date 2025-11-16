"""Large invented trades, which cross word boundaries and empty stretches that a normal day never reaches."""
from functools import cache
import random

import pytest

import pool
import reference
from test_arithmetic import ask


@pytest.mark.parametrize("spacing,fee", [(10, 500), (60, 3000)])
def test_python_and_cpp_agree_on_wide_swaps(spacing, fee):
    rng = random.Random(spacing)
    grid = {t: int(p) for t, p in zip(range(-60000, 60001), ask([("price", t, 0, 0) for t in range(-60000, 60001)]))}
    ratio = cache(lambda t: grid[t] if t in grid else int(ask([("price", t, 0, 0)])[0]))
