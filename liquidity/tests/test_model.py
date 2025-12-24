import numpy as np
import pytest

import model

START = 1_800_000_000
ROOT = np.sqrt(1e12 / 2000) * model.Q96  # 2,000 dollars per ETH
POOL = {"fee_ppm": 500, "tick_spacing": 10}


def day(n=2000, seed=0, prices=None, own_steps=None, fee_protocol=0, changes=(), offset=0, **options):
    """An invented day: one trade per block unless steps are given."""
    rng = np.random.default_rng(seed)
    times = START + offset + 12 * np.arange(n)
    second = np.arange(START - 4000, START + 12 * n + 400)
    if prices is None:
        prices = 2000 * np.exp(np.cumsum(rng.normal(0, 1e-5, len(second))))
    rows = np.column_stack([prices, np.ones(len(second)), np.full(len(second), .5)])
    steps = own_steps or dict(block=np.arange(n) + 100.0, time=times.astype(float), swap=np.arange(n) * 1.0,
                              zero_for_one=rng.integers(0, 2, n) * 1.0, price_from=np.full(n, ROOT), price_to=np.full(n, ROOT),
                              liquidity=np.full(n, 1e19), amount_in=np.zeros(n), amount_out=np.zeros(n), fee=np.zeros(n), log_index=np.zeros(n))
    content = {"first_block": 100, "end_block": 100 + n, "base_fee": [10**8] * n,
               "events": [[100 + i, 0, int(t), "swap"] for i, t in enumerate(times)]}
    return model.Day("test", START, POOL, content, steps, (second, rows), fee_protocol, list(changes), **options)


def one_trade(zero_for_one, amount_in, amount_out, fee, liquidity=1e6, log_index=0):
    return {k: np.array([float(v)]) for k, v in dict(
        block=105, time=START + 60, swap=0, zero_for_one=zero_for_one, price_from=ROOT, price_to=ROOT,
        liquidity=liquidity, amount_in=amount_in, amount_out=amount_out, fee=fee, log_index=log_index).items()}


def test_one_trade_by_hand():
    # A trader sells 2,000 dollars for 1 ETH and pays a 1 dollar fee. ETH is worth 2,010 at the markout.
    # With almost no other liquidity the position takes the whole trade: 2000 + 1 - 2010 = -9.
    second = np.arange(START - 4000, START + 24_400)
    prices = np.where(second > START + 60, 2010.0, 2000.0)
    d = day(prices=prices, own_steps=one_trade(1, 2000e6, 1e18, 1e6))
    assert np.isclose(d.result.sum(), -9, atol=1e-3) and np.flatnonzero(d.result).tolist() == [5]
    # The other way round, buying ETH at 2,000 before it rises, gains: 2010 + fee 0.0005 ETH - 2000.
    d = day(prices=prices, own_steps=one_trade(0, 1e18, 2000e6, 5e14))
    assert np.isclose(d.result.sum(), 10 + .0005 * 2010, atol=1e-3)
    # The protocol keeps a quarter of the fee.
    d = day(prices=prices, own_steps=one_trade(1, 2000e6, 1e18, 1e6), fee_protocol=68)
    assert np.isclose(d.result.sum(), -9.25, atol=1e-3)


def test_share_is_diluted_and_range_is_respected():
    full = day(own_steps=one_trade(1, 2000e6, 0, 0)).result.sum()
    own = model.POSITION["capital_usd"]
    big = one_trade(1, 2000e6, 0, 0, liquidity=1e30)
    assert full == pytest.approx(2000, rel=1e-6) and day(own_steps=big).result.sum() < 1e-3 and own > 0
    outside = one_trade(1, 2000e6, 0, 0)
    first = {k: v.copy() for k, v in outside.items()}
    first["block"][0] = 101
    outside["price_from"][0] = outside["price_to"][0] = ROOT * 1.05  # more than 5% away in price
    both = {k: np.concatenate([first[k], outside[k]]) for k in first}
    assert np.flatnonzero(day(own_steps=both).result).tolist() == [1]


def test_position_is_worth_its_capital():
    d = day()
    # Equal parts at the centre, up to the small asymmetry of a percentage range.
    assert d.eth[0] * 2000 == pytest.approx(500_000, rel=0.03)


def test_signals_take_effect_late_and_hold():
    signal = np.array([0, -1, 0, 0, 1, 0, 0, 0])
    assert model.follow(signal, 2).tolist() == [True, True, True, False, False, False, True, True]
    assert model.follow(signal, 1).tolist() == [True, True, False, False, False, True, True, True]


def test_costs_of_leaving_and_returning(monkeypatch):
    d = day()
    d.result[:] = 1.0
    d.switch_usd[:] = 3.0
    d.price[:] = 2000.0
    d.eth[:] = 250.0
    d.eth[20:] = 240.0
    inside = np.ones(len(d.result), bool)
    inside[10:30] = False
    monkeypatch.setattr(model, "states", lambda *a: inside)
    r = model.account(d, "ridge", {})
    assert r["switches"] == 2 and r["gas"] == 6 and r["rebalance"] == pytest.approx(10 * 2000 / 1e4)
    assert r["net"] == pytest.approx(len(d.result) - 20 - 6 - 2)


def test_the_future_cannot_change_a_decision():
    n, cut = 2000, 1000
    second = np.arange(START - 4000, START + 12 * n + 400)
    a = 2000 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 2e-5, len(second))))
    b = a.copy()
    later = second > START + 12 * cut + 4
    b[later] *= 1.02
    rng = np.random.default_rng(2)

    def steps(changed):
        s = {k: v.copy() for k, v in dict(
            block=np.arange(n) + 100.0, time=START + 12.0 * np.arange(n), swap=np.arange(n) * 1.0,
            zero_for_one=np.tile([1.0, 0.0], n // 2), price_from=np.full(n, ROOT), price_to=ROOT * (1 + 1e-4 * walk),
            liquidity=np.full(n, 1e19), amount_in=np.tile([2000e6, 1e18], n // 2), amount_out=np.tile([1e18, 2000e6], n // 2),
            fee=np.tile([1e6, 5e14], n // 2), log_index=np.zeros(n)).items()}
        if changed:
            s["price_to"][cut + 1:] *= 1.01
            s["amount_in"][cut + 1:] *= 3
        return s
    walk = rng.normal(0, 1, n)
    for markout in (12, 60, 300):
        x, y = (day(prices=p, own_steps=steps(c), markout=markout) for p, c in ((a, False), (b, True)))
        assert np.array_equal(x.x[:cut + 1], y.x[:cut + 1]), markout
        assert not np.array_equal(x.x[cut + 1:], y.x[cut + 1:])


def test_assumed_block_times_are_never_late():
    rng = np.random.default_rng(3)
    for _ in range(300):
        n = 40
        true = START + 11 + 12 * (np.arange(n) + np.cumsum(rng.random(n) < .2))  # some slots are empty, also the first
        shown = np.flatnonzero(rng.random(n) < rng.choice([.05, .3])).tolist() or [n - 1]
        content = {"first_block": 7, "end_block": 7 + n, "events": [[7 + i, 0, int(true[i]), "swap"] for i in shown]}
        assumed = model.block_times(content, START)
        assert (assumed <= true).all() and (assumed[shown] == true[shown]).all() and assumed[0] >= START


def test_an_empty_slot_before_the_first_event():
    content = {"first_block": 0, "end_block": 3, "events": [[2, 0, START + 47, "swap"]]}  # true times 11, 23, 47 or 11, 35, 47
    assert (model.block_times(content, START) - START).tolist() == [0, 12, 47]


def test_impossible_block_times_are_refused():
    for event in ([1, 0, START + 5, "swap"], [0, 0, START - 1, "swap"]):  # 5 s after the first block, and before the day
        with pytest.raises(ValueError):
            model.block_times({"first_block": 0, "end_block": 2, "events": [event]}, START)


@pytest.mark.parametrize("markout", [12, 60, 300])
def test_training_labels_use_no_price_from_the_next_day(markout):
    n = 7200
    second = np.arange(START - 4000, START + 86400 + 400)
    trades = {k: np.concatenate([one_trade(1, 2000e6, 1e18, 0)[k]] * 40) for k in one_trade(1, 0, 0, 0)}
    trades["block"], trades["swap"] = 100.0 + np.arange(n - 40, n), np.arange(40.0)
    trades["time"] = START + 12.0 * np.arange(n - 40, n) + 11  # the last trade is one second before midnight
    a, b = (day(n, prices=np.where(second > START + 86400, later, 2000.0), own_steps=trades, markout=markout, offset=11)
            for later in (2000.0, 2500.0))
    assert np.array_equal(a.complete, b.complete) and a.complete.any()
    assert np.array_equal(a.y[a.complete], b.y[b.complete])
    assert not np.array_equal(a.y, b.y), "the test must include trades that do reach the next day"


def test_protocol_cut_starts_at_its_place_in_the_block():
    first, second = one_trade(1, 0, 0, 1e6, log_index=1), one_trade(1, 0, 0, 1e6, log_index=5)
    both = {k: np.concatenate([first[k], second[k]]) for k in first}
    earned = lambda *change: day(own_steps=both, changes=[change]).result.sum()
    assert earned(105, 3, 68) == pytest.approx(1.75)  # between the two trades
    assert earned(105, 0, 68) == pytest.approx(1.5)
    assert earned(105, 9, 68) == pytest.approx(2)
    assert earned(104, 9, 68) == pytest.approx(1.5)


def test_ridge_ignores_a_constant_feature():
    y = np.arange(50.0)
    for constant in (0.0, 0.1, 1e6):
        x = np.column_stack([np.full(50, constant), y])
        got = model.Ridge(0.01).fit(x, y).predict(x)
        assert np.isfinite(got).all() and np.allclose(got, model.Ridge(0.01).fit(x[:, 1:], y).predict(x[:, 1:]))
        assert np.isfinite(model.Ridge(0.01).fit(x, y).predict(x + [[1, 0]])).all()  # it may vary later


def test_ridge_steps_aside_only_when_losses_are_predictable():
    def built(seed, predictable):
        d = day(6000, seed)
        rng = np.random.default_rng(seed + 100)
        bad = np.repeat(rng.random(60) < .4, 100)
        d.result = np.where(bad, -4.0, 4.0) + rng.normal(0, 5, 6000)
        shown = bad if predictable else np.repeat(rng.random(60) < .4, 100)
        d.x = np.column_stack([shown + rng.normal(0, .05, 6000)] + [rng.normal(size=6000) for _ in model.FEATURES[1:]])
        total = np.concatenate([[0], np.cumsum(d.result)]) * 1e4 / d.capital
        i = np.arange(6000) + d.effective
        d.y = total[np.minimum(i + model.HORIZON, 6000)] - total[np.minimum(i, 6000)]
        return d
    for predictable in (True, False):
        days = [built(s, predictable) for s in range(6)]
        chosen, _ = model.choose(days[:3], days[3:4])
        result = model.primary(model.score(days[4:], chosen), "always_in", block=1)
        gain = result["ridge_minus_baseline_usd_per_day"]
        assert gain > 3000 if predictable else gain < 300
