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
    wide, ticks, gross = 50_000 // spacing * spacing, {}, {}
    base = 10**18
    for lower, upper, l in [(-wide, wide, base)] + [
            (*sorted(rng.sample(range(-1500, 1500), 2)), rng.randrange(base // 5, base * 3)) for _ in range(12)]:
        if (lower, upper) != (-wide, wide):
            lower, upper = lower * spacing, upper * spacing
        for t, v in ((lower, l), (upper, -l)):
            ticks[t], gross[t] = ticks.get(t, 0) + v, gross.get(t, 0) + l
    # Start exactly one grid step below a word boundary, where the two search directions differ most.
    tick = 256 * spacing - 1
    p = {"fee": fee, "spacing": spacing, "ticks": ticks, "price": ratio(tick), "tick": tick,
         "liquidity": sum(v for t, v in ticks.items() if t <= tick)}
    state = {"sqrt_price": str(p["price"]), "tick": tick, "liquidity": str(p["liquidity"]),
             "ticks": [[t, str(ticks[t]), str(gross[t])] for t in sorted(ticks)]}
    events, visited = [], set()
    for i in range(400):
        down = p["tick"] > 0 if rng.random() < .8 else rng.random() < .5
        if abs(p["tick"]) > 20_000:
            down = p["tick"] > 0
        by_input = rng.random() < .5
        amount = max(1, int(p["liquidity"] * 10 ** rng.uniform(-3, -.5)))
        if not by_input:  # stay within what the pool holds
            amount //= 4
        paid, got = reference.swap(p, ratio, down, amount, by_input)
        a0, a1 = (paid, -got) if down else (-got, paid)
        events.append([i, 0, i, "swap", str(a0), str(a1), str(p["price"]), str(p["liquidity"]), str(p["tick"])])
        visited.add(p["tick"] // spacing // 256)
    assert len(visited) >= 2
    _, final, counts = pool.replay({"fee_ppm": fee, "tick_spacing": spacing}, state, [{"events": events}])
    assert counts["swaps"] == 400 and counts["steps"] > 450
    assert (final["sqrt_price"], final["tick"], final["liquidity"]) == (str(p["price"]), p["tick"], str(p["liquidity"]))
    assert counts["exact_in"] > 100 and counts["exact_out"] > 50
