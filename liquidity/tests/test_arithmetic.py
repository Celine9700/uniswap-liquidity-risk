"""The hand-written 256-bit arithmetic against Python's integers."""
from decimal import Decimal, getcontext
import random
import subprocess

import pool

TOP = 2**256


def ask(lines):
    text = "\n".join(" ".join(map(str, x)) for x in lines) + "\n"
    out = subprocess.run([pool.program("arith")], input=text, capture_output=True, text=True, check=True).stdout.split()
    assert len(out) == len(lines)
    return out


def test_multiply_then_divide():
    rng = random.Random(1)
    # Mostly random widths, plus values that force Knuth's rare correction step.
    edge = [0, 1, 2**32 - 1, 2**32, 2**64 - 1, 2**64, 2**128 - 1, 2**128, 2**160 - 1, 2**255, TOP - 1, TOP - 2**128, TOP - 2**224]
