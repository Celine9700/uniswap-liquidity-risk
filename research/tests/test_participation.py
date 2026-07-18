"""Verify dual and primal bounds independently by enumerating small decisions."""
from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from research.lp_study import account, participation_bounds, trim_pauses
