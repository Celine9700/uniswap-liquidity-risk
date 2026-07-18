"""Tiny offline checks independent of the replay executable or any dated inputs."""
from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from research.lp_study import account, exposure, oracle, quota_path, single_paths, training_rows


def manual(day, path, rate):
    # Charge switches sequentially, without the pairing or recurrence in lp_study.
    net = 0.
    for t, inside in enumerate(path):
        if t and inside != path[t - 1]:
            net -= day.switch_usd[t]
            if inside:
                net -= rate * day.price[t - 1] * abs(day.eth[t - 1] - exited)
            else:
                exited = day.eth[t - 1]
        if inside:
            net += day.result[t]
    return net


@pytest.mark.parametrize("delay", [1, 2, 3])
@pytest.mark.parametrize("rate", [0., .0001])
def test_oracle_matches_every_path(delay, rate):
    rng = np.random.default_rng(704)
    for n in range(1, 11):
        day = SimpleNamespace(result=rng.normal(0, 3, n), eth=rng.uniform(240, 260, n),
                              price=rng.uniform(1800, 2200, n), switch_usd=rng.uniform(.1, 1., n))
        prefix = (True,) * min(delay, n)
        best = max(manual(day, prefix + tail, rate)
                   for tail in product((False, True), repeat=n - len(prefix)))
        path = oracle(day, delay, rate)
        assert path[:delay].all()
        assert manual(day, path, rate) == pytest.approx(best)
        assert account(day, path, rate)["net"] == pytest.approx(best)


def test_lag_and_causality_of_targets():
    commands = np.array([-1, 0, 1, 0, -1, 1, 0])
    assert exposure(commands, 2).tolist() == [True, True, False, False, True, True, False]
    for t in range(len(commands)):
        changed = commands.copy()
        changed[t + 1:] = -1
        assert np.array_equal(exposure(changed, 2)[:t + 3], exposure(commands, 2)[:t + 3])


@pytest.mark.parametrize("delay", [1, 2, 3])
def test_single_paths_match_enumerated_restrictions(delay):
    rng = np.random.default_rng(205)
    rate = .0001
    for n in range(1, 11):
        day = SimpleNamespace(result=rng.normal(0, 5, n), eth=rng.uniform(240, 260, n),
                              price=rng.uniform(1800, 2200, n), switch_usd=rng.uniform(.1, 1., n))
        picks = single_paths(day, delay, rate)
        assert np.array_equal(picks["exit_first"], np.arange(n) < delay)
        best = manual(day, oracle(day, delay, rate), rate)
        prefix = (True,) * min(delay, n)
        all_paths = [prefix + tail for tail in product((False, True), repeat=n - len(prefix))]
        for name, allowed in (("best_single_exit", (0, 1)), ("best_single_pause", (0, 2))):
            def switches(p):
                return sum(x != y for x, y in zip(p, p[1:]))

            p = picks[name]
            assert p[:delay].all() and switches(p) in allowed
            expected = max(manual(day, q, rate) for q in all_paths if switches(q) in allowed)
            assert account(day, p, rate)["net"] == pytest.approx(expected)
            assert expected <= best + 1e-9
        assert manual(day, picks["best_single_exit"], rate) >= manual(day, picks["exit_first"], rate) - 1e-9


def test_first_exit_pays_gas_and_hindsight_can_decline():
    day = SimpleNamespace(result=np.ones(6), switch_usd=np.arange(6.), eth=np.ones(6), price=np.ones(6))
    paths = single_paths(day, 2, .0001)
    row = account(day, paths["exit_first"], .0001)
    assert row["switches"] == 1 and row["gas"] == 2 and row["net"] == 0
    assert paths["best_single_exit"].all() and paths["best_single_pause"].all()


def test_markout_purge_and_warmup():
    clock = np.arange(11, 11 + 30 * 12, 12)
    # Four decision rows have all 25 blocks. The last mark lands after the cutoff.
    keep = training_rows(clock, day_end=360, delay=2, horizon=25, markout=12, earliest=23)
    assert np.flatnonzero(keep).tolist() == [1, 2]
    # Simulate a missing slot. This pushes another apparently complete label over.
    clock[20:] += 12
    assert np.flatnonzero(training_rows(clock, 360, 2, 25, 12, 23)).tolist() == [1]


def test_terminal_exit_and_rebalance_cost_at_return():
    day = SimpleNamespace(result=np.array([3., 3., -8., 12., -20.]),
                          switch_usd=np.array([1., 1., 1., 2., 1.]),
                          eth=np.array([0., 2., 5., 1., 2.]),
                          price=np.array([0., 100., 2000., 300., 0.]))
    path = oracle(day, 2, .0001)
    assert path.tolist() == [True, True, False, True, False]
    row = account(day, path, .0001)
    assert row["switches"] == 3 and row["gas"] == 4
    assert row["rebalance"] == pytest.approx(.6)
    assert row["net"] == pytest.approx(13.4)


def test_calendar_reserves_whole_pause_and_pays_actual_switch_costs():
    # The first return costs 25 ETH * $2,000 * 1 bp. The last pause ends
    # at reset, so it pays exit gas only. Fees differ from decision estimates.
    gas = np.ones(242)
    gas[[100, 125, 225]] = [3, 5, 7]
    path = quota_path(gas, 2, 25)
    assert np.flatnonzero(path[1:] != path[:-1]).tolist() == [99, 124, 224]
    assert not path[-1]
    day = SimpleNamespace(result=np.ones(len(gas)), switch_usd=gas,
                          eth=np.arange(len(gas)), price=np.full(len(gas), 2000.))
    row = account(day, path, .0001)
    assert row["gas"] == 15 and row["rebalance"] == 5
    assert row["net"] == manual(day, path, .0001) == 180


def test_quota_uses_current_threshold_and_forces_one_block_back():
    gas = np.ones(360)
    forecast = np.full(len(gas), -2.)  # equality is insufficient
    forecast[298:] = -2.01
    gas[300] = 100.  # unseen when deciding whether to exit in block 300
    path = quota_path(gas, 2, 25, forecast)
    assert path[:300].all()
    assert not path[300:325].any() and path[325] and not path[326:351].any()


@pytest.mark.parametrize("calendar", [False, True])
def test_quota_causal_at_every_prefix_without_day_length(calendar):
    rng = np.random.default_rng(193)
    gas = rng.uniform(.1, 3., 525)
    forecast = rng.normal(0, 4., len(gas))
    base = quota_path(gas, 2, 25, None if calendar else forecast)
    assert np.all(5 * np.cumsum(base) >= 4 * np.arange(1, len(base) + 1))
    assert not base.all()
    for t in range(len(gas)):
        # Stopping the day without advance notice must leave each prefix intact.
        short = quota_path(gas[:t + 1], 2, 25, None if calendar else forecast[:t + 1])
        assert np.array_equal(short, base[:t + 1])
        other_gas, other_forecast = gas.copy(), forecast.copy()
        other_gas[t + 1:], other_forecast[t + 1:] = 9., 100.
        other = quota_path(other_gas, 2, 25, None if calendar else other_forecast)
        assert np.array_equal(base[:t + 3], other[:t + 3])
