"""Can a vault pay its withdrawals when the price falls and the pool it sells into empties?

  python stress.py        run every scenario in stress.json and write reports/stress.json

Trades use the exact pool arithmetic of the replay. The vault and the shocks are invented.
"""
import itertools
import json
from math import isqrt
import subprocess
import sys

import collect
import pool

SCENARIOS = json.loads((collect.HERE / "stress.json").read_text(encoding="utf-8"))
SAMPLE = collect.HERE / "tests" / "sample.json.gz"
USDC, ETH = 10**6, 10**18


def root_at(price):
