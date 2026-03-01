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
