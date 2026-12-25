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
def test_real_pool_matches_python_integers(dollars):
    grid = {t: int(x) for t, x in zip(range(190000, 206000), ask([("price", t, 0, 0) for t in range(190000, 206000)]))}
    ratio = cache(lambda t: grid[t] if t in grid else int(ask([("price", t, 0, 0)])[0]))
    slow = {"fee": 500, "spacing": 10, "ticks": {t: int(n) for t, n, _ in STATE["ticks"]}, "price": int(STATE["sqrt_price"]),
            "tick": STATE["tick"], "liquidity": int(STATE["liquidity"])}
    with stress.Pool(STATE) as p:
        fast = p.sell_eth(dollars * stress.USDC, 10**30, 1000)
        assert fast == reference.swap(slow, ratio, False, dollars * stress.USDC, False) and p.root == slow["price"]


def test_depth_scales_every_trade():
    amounts = []
    for share in (1, 0.5, 0.1, 0):
        with stress.Pool(STATE) as p:
            p.keep_depth(share)
            amounts.append(p.sell_eth(10**15, 10**30, stress.price_at(p.root) * 0.9)[1])
    assert amounts[1] / amounts[0] == pytest.approx(0.5, rel=1e-6) and amounts[2] / amounts[0] == pytest.approx(0.1, rel=1e-6)
    assert amounts[3] == 0


def test_too_little_eth_is_all_sold_and_the_first_try_is_undone():
    with stress.Pool(STATE) as p, stress.Pool(STATE) as q:
        paid, got = p.sell_eth(10**12, 10**18, 2000)
        assert paid == 10**18 and 0 < got < 2600 * stress.USDC
        assert q.trade(f"in 0 {10**18} {stress.root_at(2000)}") == (paid, got) and p.root == q.root


def test_bad_commands_leave_the_pool_alone():
    with stress.Pool(STATE) as p:
        for line in ("nonsense", "in 2 5 5", "out 0 5", "depth 2000000"):
            with pytest.raises(RuntimeError, match="error"):
                p.ask(line)
        assert p.sell_eth(10**9, 10**30, 2400)[1] == 10**9


@pytest.mark.parametrize("method", ["at_once", "staged"])
@pytest.mark.parametrize("options", [BASE, {"stale_oracle": True, "recovery": 0.5, "further_fall": -0.05}])
def test_every_dollar_is_accounted_for(method, options):
    r = stress.withdraw(STATE, 0.6, -0.1, 0.5, method, **options)
    v = stress.SCENARIOS["vault"]["value_usd"]
    old = stress.price_at(int(STATE["sqrt_price"]))
    last = old * 0.9 * (1 + options["further_fall"])
    held = 0.9 * v / old
    assert r["paid_usd"] + r["shortfall_usd"] == pytest.approx(r["owed_usd"])
    assert r["paid_usd"] == pytest.approx(r["from_cash_usd"] + r["raised_usd"], abs=1e-3)
    # Stayers: cash and ETH left, less gas and the debt, against 40% of an untouched vault.
    left = 0.1 * v - r["from_cash_usd"] + (held - r["eth_sold"]) * last - r["gas_usd"] - r["shortfall_usd"]
    assert r["stayers_gain_usd"] == pytest.approx(left - 0.4 * (0.1 * v + held * last), abs=1)


def test_scenarios_move_the_right_way():
    go = lambda share=.3, change=-.1, depth=.5, method="at_once", **o: stress.withdraw(STATE, share, change, depth, method, **(BASE | o))
    small = go(share=.05)
    assert small["paid_share"] == 1 and small["sales"] == 0 and small["stayers_gain_usd"] == pytest.approx(0, abs=1e-6)
    paid = [go(depth=d)["paid_usd"] for d in (1, .5, .1)]
    assert paid == sorted(paid, reverse=True) and paid[0] > paid[2]
    assert go(method="staged")["paid_share"] > go()["paid_share"]
    assert go(method="staged", recovery=0.5)["paid_share"] < go(method="staged")["paid_share"]
    stale, fresh = go(stale_oracle=True), go()
    # 30% of the vault leaves at a price 10% too high for the 90% held in ETH.
    assert stale["owed_usd"] - fresh["owed_usd"] == pytest.approx(0.3 * 0.9 * 0.1 * 20e6)
    assert stale["stayers_gain_usd"] < fresh["stayers_gain_usd"] - 500_000
    limit = stress.SCENARIOS["slippage_limit"]
    assert all(go(depth=d)["sale_cost_bp"] < 1e4 * limit for d in (1, .5, .1))
