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
    pick = lambda: rng.choice(edge) if rng.random() < .3 else rng.getrandbits(rng.randint(1, 256))
    cases = [(rng.choice(["down", "up"]), pick(), pick(), pick()) for _ in range(60_000)]
    for (op, a, b, c), got in zip(cases, ask(cases)):
        if c == 0:
            want = "zero"
        else:
            q = a * b // c if op == "down" else -(-a * b // c)
            want = str(q) if q < TOP else "overflow"
        assert got == want, (op, a, b, c)


def test_tick_prices():
    getcontext().prec = 80
