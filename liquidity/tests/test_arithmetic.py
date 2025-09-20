"""The hand-written 256-bit arithmetic against Python's integers."""
from decimal import Decimal, getcontext
import random
import subprocess

import pool

TOP = 2**256


def ask(lines):
    text = "\n".join(" ".join(map(str, x)) for x in lines) + "\n"
