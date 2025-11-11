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
            word = range(at + 1, ((at + 1) // 256) * 256 + 256)
        n = next((t for t in word if t * spacing in pool["ticks"]), word[-1]) * spacing
        target = ratio(n)
        pick = lambda pair, first: pair[0] if first else pair[1]
        need = pick(amounts(p, target, l, down, True), down)
        give = pick(amounts(p, target, l, down, False), not down)
        if by_input:
            net = left * (MILLION - fee) // MILLION
            reached = net >= need
            if reached:
                q = target
            elif down:
                q = up((l << 96) * p, (l << 96) + net * p)
            else:
                q = p + net * Q96 // l
        else:
            reached = left >= give
            if reached:
                q = target
            elif down:
                q = p - up(left * Q96, l)
            else:
                q = up((l << 96) * p, (l << 96) - left * p)
        used = pick(amounts(p, q, l, down, True), down)
        out = pick(amounts(p, q, l, down, False), not down)
        if not by_input:
            out = min(out, left)
        charge = left - used if by_input and q != target else up(used * fee, MILLION - fee)
        left -= used + charge if by_input else out
        paid, got = paid + used + charge, got + out
        pool["price"] = q
        if q == target:
            net_liquidity = pool["ticks"].get(n, 0)
            pool["liquidity"] += -net_liquidity if down else net_liquidity
            pool["tick"] = n - 1 if down else n
        elif q != p:
            low, high = -887272, 887272
            while low < high:
                m = (low + high + 1) // 2
                low, high = (m, high) if ratio(m) <= q else (low, m - 1)
            pool["tick"] = low
    return paid, got
