"""The pool's swap rule written again, slowly, with Python's integers. Only the tests use it."""
Q96, MILLION = 2**96, 10**6
up = lambda a, b: -(-a // b)


def amounts(a, b, l, down, rounding_up):
    """(token0, token1) between two prices, both rounded up or both rounded down."""
    a, b = min(a, b), max(a, b)
    if rounding_up:
        return up(up((l << 96) * (b - a), b), a), up(l * (b - a), Q96)
    return ((l << 96) * (b - a) // b) // a, l * (b - a) // Q96


def swap(pool, ratio, down, amount, by_input):
    """Change `pool` in place and return (paid in, paid out). `ratio` maps ticks to square-root prices."""
    fee, spacing, left = pool["fee"], pool["spacing"], amount
    paid = got = 0
    while left:
        p, l, at = pool["price"], pool["liquidity"], pool["tick"] // spacing
        # Look through one word of 256 possible ticks, exactly as the contract's bitmap does.
        if down:
            word = range(at, (at // 256) * 256 - 1, -1)
        else:
