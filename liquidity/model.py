"""What a position earned in each block, what could be known beforehand, and rules for stepping aside."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

import collect

PROTOCOL = collect.PROTOCOL
POSITION, DECISION = PROTOCOL["position"], PROTOCOL["decision"]
HORIZON = DECISION["horizon_blocks"]
Q96 = 2.0**96


def block_times(content, start):
    """Timestamps for every block of the UTC day that begins at `start`.

    Blocks without events get a time no later than the true one: 12 seconds after the block before,
    and the day's start for the first. Slots can be empty, so counting back from a later event could
