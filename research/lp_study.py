"""Offline LP switching experiment on a fixed development prefix.

Run from the repository root with python -B -m research.lp_study. Requires the
liquidity replay binary, main-pool dev-start and Sep 15–26 events and bars.
No collection, writes to the liquidity tree, model selection or holdout access.
"""
import hashlib
from copy import copy
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
LP = HERE.parent / "liquidity"
DATES = [datetime(2026, 9, 15, tzinfo=UTC) + timedelta(days=i) for i in range(12)]
FIT_DAYS, HOURS_WARMUP_S = 8, 3610  # one hour of 10-second returns
PENALTY, VOL_Q = 0.01, 0.90


def exposure(signal, delay):
    """Each command targets block t+delay. Zero leaves the last target intact."""
    if delay < 1:
        raise ValueError("delay must be positive")
    inside = np.ones(len(signal), bool)
    for i in range(delay, len(signal)):
        s = signal[i - delay]
        inside[i] = inside[i - 1] if s == 0 else s > 0
    return inside


def quota_path(gas, delay, duration, forecast=None):
    """Schedule a full absence only if previously committed uptime covers it.

    One inside block earns one credit, one outside block consumes four. A
    nonnegative balance means >=80% participation in every prefix. Each block
    is committed at t+delay. Only the observation at t can trigger a new pause.
    The calendar requires no forecast. UTC reset simply stops the stream.
    """
    if min(delay, duration) < 1:
        raise ValueError("delay and duration must be positive")
    inside = np.ones(len(gas), bool)
    credit, remaining = delay, 0  # the opening blocks are irrevocably inside
    for i in range(delay, len(gas)):
        t = i - delay
        if not remaining and inside[i - 1] and credit >= 4 * duration:
            if forecast is None or forecast[t] < -2 * gas[t]:
                remaining = duration
        if remaining:
            inside[i] = False
            remaining -= 1
            credit -= 4
        else:
            credit += 1
    return inside


def account(day, inside, rate):
    """Cost switches at effective blocks and rebalance on each paired return."""
