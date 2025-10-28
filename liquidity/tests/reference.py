"""The pool's swap rule written again, slowly, with Python's integers. Only the tests use it."""
Q96, MILLION = 2**96, 10**6
up = lambda a, b: -(-a // b)
