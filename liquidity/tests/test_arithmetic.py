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
    ticks = sorted({*range(-887272, 887273, 7919), -887272, -1, 0, 1, 887272, 196000, 197143})
    prices = [int(x) for x in ask([("price", t, 0, 0) for t in ticks])]
    assert prices[0] == 4295128739 and prices[-1] == 1461446703485210103287273052203988822378723970342  # the contract's limits
    for t, p in zip(ticks, prices):
        exact = Decimal("1.0001") ** (Decimal(t) / 2) * 2**96
        # The contract multiplies up to 20 factors held to 128 fractional bits, and the running
        # product shrinks towards 2**64 at the extreme ticks, so its own error grows with |tick|.
        contract_error = exact * 40 * Decimal(1.0001) ** (Decimal(abs(t)) / 2) / 2**128
        assert abs(Decimal(p) - exact) <= 1 + contract_error, t
    assert ask([("tick", p, 0, 0) for p in prices]) == [str(t) for t in ticks]
    assert ask([("tick", p - 1, 0, 0) for p in prices[1:]]) == [str(t - 1) for t in ticks[1:]]
