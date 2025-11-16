"""Large invented trades, which cross word boundaries and empty stretches that a normal day never reaches."""
from functools import cache
import random

import pytest

import pool
import reference
from test_arithmetic import ask


@pytest.mark.parametrize("spacing,fee", [(10, 500), (60, 3000)])
def test_python_and_cpp_agree_on_wide_swaps(spacing, fee):
