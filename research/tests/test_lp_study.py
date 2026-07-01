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
