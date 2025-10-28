"""The pool's swap rule written again, slowly, with Python's integers. Only the tests use it."""
Q96, MILLION = 2**96, 10**6
up = lambda a, b: -(-a // b)


def amounts(a, b, l, down, rounding_up):
    """(token0, token1) between two prices, both rounded up or both rounded down."""
    a, b = min(a, b), max(a, b)
    if rounding_up:
