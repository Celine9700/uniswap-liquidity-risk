"""What a position earned in each block, what could be known beforehand, and rules for stepping aside."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

import collect

PROTOCOL = collect.PROTOCOL
POSITION, DECISION = PROTOCOL["position"], PROTOCOL["decision"]
HORIZON = DECISION["horizon_blocks"]
Q96 = 2.0**96


def block_times(content, start):
    """Timestamps for every block of the UTC day that begins at `start`.

    Blocks without events get a time no later than the true one: 12 seconds after the block before,
    and the day's start for the first. Slots can be empty, so counting back from a later event could
    be too late. A time that is too early only makes a decision use older prices.
    """
    first, n = content["first_block"], content["end_block"] - content["first_block"]
    known = np.full(n, -1, np.int64)
    for e in content["events"]:
        known[e[0] - first] = e[2]
    steps = 12 * np.arange(n)
    have = known >= 0
    if not have.any():
        raise ValueError("No events in the day")
    base = np.where(have, known - steps, start)
    base[0] = max(base[0], start)
    times = np.maximum.accumulate(base) + steps
    if (times[have] != known[have]).any() or (np.diff(times) < 12).any():
        raise ValueError("Inconsistent block times")
    return times


def protocol_shares(packed):
    """The protocol's share of the fee on token0 and token1, from the contract's packed setting."""
    return [1 / f if f else 0.0 for f in (packed % 16, packed >> 4)]


def trailing(x, n, lag=0):
    """Sum of the n values ending `lag` places back. Early rows use what exists."""
    total = np.concatenate([[0.0], np.cumsum(x)])
    end = np.clip(np.arange(1, len(x) + 1) - lag, 0, None)
    return total[end] - total[np.clip(end - n, 0, None)]


class Day:
    def __init__(self, name, start, pool, content, steps, quotes, protocol_fee, fee_changes, markout=None, effective=None,
                 capital=None):
        self.name = name
        self.capital = capital or POSITION["capital_usd"]
        self.effective = effective or DECISION["effective_blocks_later"]
        markout = markout or PROTOCOL["accounting"]["markout_seconds"]
        first, n = content["first_block"], content["end_block"] - content["first_block"]
        times = block_times(content, start)
        second, rows = quotes

        def known_at(t):  # index of the last one-second bar that had ended by time t
            i = np.searchsorted(second, t, side="right") - 1
            if (i < 0).any() or (t - second[i] > 60).any():
                raise ValueError(f"No recent Binance price on {name}")
            return i
        close = rows[:, 0]

        # Position: equal liquidity across the range, sized to the capital at the opening price.
        usd = lambda root: 1e12 / (root / Q96) ** 2
        open_root = steps["price_from"][0]
        p0, width = usd(open_root), POSITION["half_width"]
        low, high = open_root / np.sqrt(1 + width), open_root / np.sqrt(1 - width)  # root price falls as ETH rises
        eth_raw = lambda root: (np.clip(root, low, high) - low) / Q96
        usdc_raw = lambda root: Q96 / np.clip(root, low, high) - Q96 / high
        own = self.capital / (usdc_raw(open_root) / 1e6 + eth_raw(open_root) / 1e18 * p0)

        # Income of each trade segment, at the position's share of the liquidity it met.
        middle = (steps["price_from"] + steps["price_to"]) / 2
        share = np.where((middle >= low) & (middle <= high), own / (steps["liquidity"] + own), 0.0)
        at = (steps["block"] - first).astype(int)
        cut = np.full((len(at), 2), protocol_shares(protocol_fee))
        for block, log_index, packed in fee_changes:  # applies to later trades, also within the same block
            after = (steps["block"] > block) | ((steps["block"] == block) & (steps["log_index"] > log_index))
            cut[after] = protocol_shares(packed)
        price = close[known_at(steps["time"].astype(np.int64) + markout)]
        down = steps["zero_for_one"] == 1
        in_usd = np.where(down, 1 / 1e6, price / 1e18)
        out_usd = np.where(down, price / 1e18, 1 / 1e6)
        kept = 1 - np.where(down, cut[:, 0], cut[:, 1])
        income = share * ((steps["amount_in"] + steps["fee"] * kept) * in_usd - steps["amount_out"] * out_usd)
        self.result = np.bincount(at, income, n)
        self.fees = float((share * steps["fee"] * kept * in_usd).sum())
        # Volume is a feature, so it is valued at the price of its own moment, not at the markout.
        then = close[known_at(steps["time"].astype(np.int64))]
        volume = np.bincount(at, steps["amount_in"] * np.where(down, 1 / 1e6, then / 1e18), n)

        # Pool price after each block. Blocks without trades keep the previous one.
        last = np.full(n, -1)
        last[at] = np.arange(len(at))
        last = np.maximum.accumulate(last)
        root = np.where(last >= 0, steps["price_to"][last], open_root)

        # Everything below is known at `now`, a few seconds after the block.
        now = known_at(times + DECISION["information_seconds_after_block"])
        self.price = close[now]
        fee_gwei = np.array(content["base_fee"], float) / 1e9
        self.switch_usd = DECISION["gas_units_per_switch"] * (fee_gwei + DECISION["priority_fee_gwei"]) * 1e-9 * self.price
        self.eth = own * eth_raw(root) / 1e18
        moves = np.zeros(len(close))
        moves[10:] = (1e4 * (close[10:] / close[:-10] - 1)) ** 2
        rolling = lambda x, k: trailing(x, k)[now] / k
        gap = 1e4 * (usd(root) / self.price - 1)
        lag = max(0, int(np.ceil((markout - DECISION["information_seconds_after_block"]) / 12)))
        hour = 2 * np.pi * ((times - start) % 86400) / 86400
        bp = 1e4 / self.capital
        self.x = np.column_stack([
            np.abs(gap), np.maximum(np.abs(gap) - pool["fee_ppm"] / 100, 0),
            np.sqrt(rolling(moves, 60)), np.sqrt(rolling(moves, 600)), np.sqrt(rolling(moves, 3600)),
            np.log1p(rolling(rows[:, 1], 60)), np.abs(rolling(2 * rows[:, 2] - rows[:, 1], 60)),
            np.log1p(trailing(volume, 25)), trailing(self.result * bp, 25, lag), trailing(self.result * bp, 300, lag),
            np.log(fee_gwei), np.sin(hour), np.cos(hour)])
        self.volatility = self.x[:, FEATURES.index("volatility_10m")]
        # Result over the horizon that a decision made now can still affect, in bp of capital.
        total = np.concatenate([[0.0], np.cumsum(self.result * bp)])
        begin = np.arange(n) + self.effective
        # A label is usable for training only if every price it needs falls inside this UTC day, so
        # the last training day never sees a validation price.
        last = np.minimum(begin + HORIZON, n) - 1
        self.complete = (begin + HORIZON <= n) & (times[last] + markout <= start + 86400)
        self.y = total[np.minimum(begin + HORIZON, n)] - total[np.minimum(begin, n)]


FEATURES = ("gap gap_beyond_fee volatility_1m volatility_10m volatility_1h exchange_volume exchange_imbalance "
            "pool_volume recent_result_5m recent_result_1h gas_price hour_sin hour_cos").split()


class Ridge:
    def __init__(self, penalty):
        self.penalty = penalty

    def fit(self, x, y):
        self.centre, self.scale, self.level = x.mean(axis=0), x.std(axis=0), y.mean()
        self.scale[self.scale <= 1e-12 * np.maximum(1, np.abs(self.centre))] = np.inf  # a constant column says nothing
        z = (x - self.centre) / self.scale
        self.slopes = np.linalg.solve(z.T @ z / len(y) + self.penalty * np.eye(x.shape[1]), z.T @ (y - self.level) / len(y))
        return self

    def predict(self, x):
        return self.level + (x - self.centre) / self.scale @ self.slopes


def follow(signal, effective):
    """Turn leave (-1), return (+1) and no-view (0) signals into the state in force at each block."""
    index = np.where(signal != 0, np.arange(len(signal)), -1)
    held = np.maximum.accumulate(index)
    wanted = np.where(held >= 0, signal[held], 1) > 0  # every day opens with the position in place
    return np.concatenate([np.ones(effective, bool), wanted[:-effective]])


def states(day, policy, chosen):
    if policy in ("always_in", "always_out"):
        return np.full(len(day.result), policy == "always_in")
    fitted = chosen[policy]["model"]
    if policy == "volatility_rule":
        return follow(np.where(day.volatility > fitted, -1, 1), day.effective)
    dollars = fitted.predict(day.x) * day.capital / 1e4
    return follow(np.where(dollars < -day.switch_usd, -1, np.where(dollars > day.switch_usd, 1, 0)), day.effective)


def account(day, policy, chosen):
    """Net dollars for one day, with every cost of moving."""
    inside = states(day, policy, chosen)
    if policy == "always_out":
        return {"net": 0.0, "gas": 0.0, "rebalance": 0.0, "switches": 0, "inside": 0.0}
    change = np.flatnonzero(np.diff(inside.astype(int))) + 1
    back = change[inside[change]]
    left = change[~inside[change]]
    # The pool state a block opens with is the one the previous block closed with.
    moved = np.abs(day.eth[back - 1] - day.eth[left[:len(back)] - 1]) * day.price[back - 1]
    gas, rebalance = float(day.switch_usd[change].sum()), float(moved.sum()) * DECISION["rebalance_cost_bp"] / 1e4
    return {"net": float(day.result[inside].sum()) - gas - rebalance, "gas": gas, "rebalance": rebalance,
            "switches": len(change), "inside": float(inside.mean())}


def score(days, chosen):
    report = {"days": [d.name for d in days], "fees_usd_per_day": float(np.mean([d.fees for d in days])), "policies": {}}
    for policy in PROTOCOL["policies"]:
        if policy in ("always_in", "always_out") or policy in chosen:
            rows = [account(d, policy, chosen) for d in days]
            mean = lambda k: float(np.mean([r[k] for r in rows]))
            daily = [r["net"] for r in rows]
            report["policies"][policy] = {
                "mean_usd": mean("net"), "worst_day_usd": min(daily), "share_in": mean("inside"), "gas_usd": mean("gas"),
                "rebalance_usd": mean("rebalance"), "switches_per_day": mean("switches"), "daily_usd": daily}
    return report


def choose(train, validation):
    """Fit every listed setting on training days, keep the best on validation. Earlier setting wins ties."""
    rows = [d.complete for d in train]
    x = np.concatenate([d.x[r] for d, r in zip(train, rows)])
    y = np.concatenate([d.y[r] for d, r in zip(train, rows)])
    s = PROTOCOL["settings"]
    volatility = np.concatenate([d.volatility for d in train])
    candidates = [("volatility_rule", q, lambda q=q: float(np.quantile(volatility, q))) for q in s["volatility_quantile"]]
    candidates += [("ridge", p, lambda p=p: Ridge(p).fit(x, y)) for p in s["ridge_penalty"]]
    candidates += [("boosted_trees", k, lambda k=k: HistGradientBoostingRegressor(
        max_iter=k, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=500, early_stopping=False,
        random_state=0).fit(x, y)) for k in s["boosted_trees_iterations"]]
    chosen, best, log = {}, {}, []
    for policy, setting, build in candidates:
        fitted = build()
        value = score(validation, {policy: {"model": fitted}})["policies"][policy]["mean_usd"]
        log.append({"policy": policy, "setting": setting, "validation_usd_per_day": value})
        if policy not in best or value > best[policy]:
            best[policy], chosen[policy] = value, {"model": fitted, "setting": setting}
    return chosen, log


def better_baseline(validation):
    return max(("always_in", "always_out"), key=lambda k: validation["policies"][k]["mean_usd"])


def primary(report, baseline, draws=10_000, block=3):
    gain = np.array(report["policies"]["ridge"]["daily_usd"]) - np.array(report["policies"][baseline]["daily_usd"])
    n = len(gain)
    rng = np.random.default_rng(20261224)
    starts = rng.integers(0, n - block + 1, (draws, -(-n // block)))
    sample = (starts[..., None] + np.arange(block)).reshape(draws, -1)[:, :n]
    low, high = np.quantile(gain[sample].mean(axis=1), [0.025, 0.975])
    return {"baseline": baseline, "ridge_minus_baseline_usd_per_day": float(gain.mean()), "interval_95": [float(low), float(high)],
            "days_better": int((gain > 0).sum()), "days": n}
