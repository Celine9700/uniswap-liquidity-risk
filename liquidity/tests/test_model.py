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
