"""The what-if pool against Python integers and hand formulas, then the vault's books."""
from functools import cache

import pytest

import collect
import pool
import reference
import stress
from test_arithmetic import ask

STATE = collect.read(stress.SAMPLE)["state"]
FEE = 500 / 1e6
BASE = {"stale_oracle": False, "recovery": 1.0, "further_fall": 0.0}


def wide(liquidity=10**19, price=2500):
    """One position from nearly zero to nearly infinity, so every price has the same depth."""
    root = stress.root_at(price)
    grid = ask([("price", t, 0, 0) for t in range(198000, 198200)])
    tick = 198000 + max(i for i, p in enumerate(grid) if int(p) <= root)
    return {"sqrt_price": str(root), "tick": tick, "liquidity": str(liquidity),
            "ticks": [[-887270, str(liquidity), str(liquidity)], [887270, str(-liquidity), str(liquidity)]]}


def test_constant_depth_has_a_closed_form():
    l, price, lowest = 10**19, 2500.0, 2450.0
    with stress.Pool(wide()) as p:
        paid, got = p.sell_eth(10**15, 10**30, lowest)
    a, b = (1e6 / x**0.5 for x in (price, lowest))  # square-root prices in token units
    assert got == pytest.approx(l * (1 / a - 1 / b), rel=1e-6)
    assert paid == pytest.approx(l * (b - a) / (1 - FEE), rel=1e-6)


@pytest.mark.parametrize("dollars", [50_000, 1_500_000, 8_000_000])
