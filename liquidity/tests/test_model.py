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
