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
