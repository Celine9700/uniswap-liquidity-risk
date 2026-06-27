"""Offline LP switching experiment on a fixed development prefix.

Run from the repository root with python -B -m research.lp_study. Requires the
liquidity replay binary, main-pool dev-start and Sep 15–26 events and bars.
No collection, writes to the liquidity tree, model selection or holdout access.
"""
import hashlib
from copy import copy
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
LP = HERE.parent / "liquidity"
DATES = [datetime(2026, 9, 15, tzinfo=UTC) + timedelta(days=i) for i in range(12)]
FIT_DAYS, HOURS_WARMUP_S = 8, 3610  # one hour of 10-second returns
PENALTY, VOL_Q = 0.01, 0.90


def exposure(signal, delay):
    """Each command targets block t+delay. Zero leaves the last target intact."""
    if delay < 1:
        raise ValueError("delay must be positive")
    inside = np.ones(len(signal), bool)
    for i in range(delay, len(signal)):
        s = signal[i - delay]
        inside[i] = inside[i - 1] if s == 0 else s > 0
    return inside


def quota_path(gas, delay, duration, forecast=None):
    """Schedule a full absence only if previously committed uptime covers it.

    One inside block earns one credit, one outside block consumes four. A
    nonnegative balance means >=80% participation in every prefix. Each block
    is committed at t+delay. Only the observation at t can trigger a new pause.
    The calendar requires no forecast. UTC reset simply stops the stream.
    """
    if min(delay, duration) < 1:
        raise ValueError("delay and duration must be positive")
    inside = np.ones(len(gas), bool)
    credit, remaining = delay, 0  # the opening blocks are irrevocably inside
    for i in range(delay, len(gas)):
        t = i - delay
        if not remaining and inside[i - 1] and credit >= 4 * duration:
            if forecast is None or forecast[t] < -2 * gas[t]:
                remaining = duration
        if remaining:
            inside[i] = False
            remaining -= 1
            credit -= 4
        else:
            credit += 1
    return inside


def account(day, inside, rate):
    """Cost switches at effective blocks and rebalance on each paired return."""
    switches = np.flatnonzero(inside[1:] != inside[:-1]) + 1
    if len(switches) and not inside[0]:
        raise ValueError("active paths must start inside")
    back = switches[1::2] - 1
    left = switches[::2][:len(back)] - 1
    moved = np.abs(day.eth[back] - day.eth[left]) * day.price[back]
    gross = float(day.result[inside].sum())
    gas = float(day.switch_usd[switches].sum())
    rebalance = float(moved.sum() * rate)
    return dict(gross=gross, gas=gas, rebalance=rebalance, net=gross - gas - rebalance,
                switches=len(switches), fraction_in=float(inside.mean()))


def single_paths(day, delay, rate):
    """One causal immediate exit and two restricted perfect-foresight paths.

    The hindsight alternatives may stay in all day. A pause must return before
    reset. A permanent exit may never return. Costs apply at effective blocks.
    """
    if delay < 1:
        raise ValueError("delay must be positive")
    n = len(day.result)
    paths = {name: np.ones(n, bool) for name in ("exit_first", "best_single_exit", "best_single_pause")}
    paths["exit_first"][delay:] = False
    if delay >= n:
        return paths
    # Leaving at j banks the first j rewards less exit gas. For a closed
    # pause, compare this cash with the foregone prefix through each return i.
    prefix = np.r_[0., np.cumsum(day.result)]
    bank = prefix[:-1] - day.switch_usd
    end = delay + int(bank[delay:].argmax())
    if bank[end] > prefix[n]:
        paths["best_single_exit"][end:] = False
    gain, left, back = 0., 0, 0
    for i in range(delay + 1, n):
        units = np.abs(day.eth[delay - 1:i - 1] - day.eth[i - 1])
        gains = bank[delay:i] - prefix[i] - day.switch_usd[i] - rate * day.price[i - 1] * units
        k = int(gains.argmax())
        if gains[k] > gain:
            gain, left, back = gains[k], k + delay, i
    paths["best_single_pause"][left:back] = False
    return paths


def oracle(day, delay, rate):
    """Best hindsight path conditional on opening in, including rebalancing.

    best[i] ends inside just before block i. An exit at j banks best[j]-gas[j].
    Returning at i costs gas[i] plus a rebalance tied to both j and i. Compare
    every j < i with staying in. The final exit may remain open at UTC reset.
    O(n²) time, O(n) storage. The oracle knows the future at every decision.
    """
    result, gas = day.result, day.switch_usd
    n = len(result)
    if delay < 1:
        raise ValueError("delay must be positive")
    path = np.ones(n, bool)
    if n <= delay:
        return path
    best = np.r_[0., np.cumsum(result)]
    bank = np.empty(n)
    prior_exit = np.full(n, -1)
    for i in range(delay, n):
        bank[i] = best[i] - gas[i]
        value = best[i]
        if i > delay:
            units = np.abs(day.eth[delay - 1:i - 1] - day.eth[i - 1])
            returns = bank[delay:i] - gas[i] - rate * day.price[i - 1] * units
            k = int(returns.argmax())
            if returns[k] > value:
                value, prior_exit[i] = returns[k], k + delay
        best[i + 1] = value + result[i]
    end = delay + int(bank[delay:].argmax())
    i = end if bank[end] > best[n] else n
    path[i:] = False
    while i > delay:
        i -= 1
        j = prior_exit[i]
        if j >= 0:
            path[j:i] = False
            i = j
    if not np.isclose(account(day, path, rate)["net"], max(best[n], bank[end]), atol=1e-7, rtol=1e-10):
        raise ValueError("oracle reconstruction failed")
    return path


def trim_pauses(path):
    """A feasible hindsight witness. Shorten each absence from its left edge."""
    out = path.copy()
    starts = np.flatnonzero(~out & np.r_[True, out[:-1]])
    stops = np.flatnonzero(~out & np.r_[out[1:], True]) + 1
    used = 0
    for start, stop in zip(starts, stops):
        # With this the last absence before stop, the tightest prefix is stop.
        length = min(stop - start, stop // 5 - used)
        out[start:stop - length] = True
        used += length
    return out


def participation_bounds(day, delay, rate, rounds=32):
    """Bound the best hindsight path with >=80% posted at every prefix.

    A small LP mixes paths with prefix constraints imposed in expectation.
    Its dual prices each prefix. The unrestricted DP finds the most profitable
    path at those prices, giving a valid upper bound at every iteration.
    The best trimmed single path is a lower bound, not a causal policy.
    """
    n = len(day.result)
    if n == 0 or rounds < 1:
        raise ValueError("Empty path or no pricing rounds")
    required = (4 * np.arange(1, n + 1) + 4) // 5
    paths = [np.ones(n, bool)]
    scores = [account(day, paths[0], rate)["net"]]
    lower, upper, mix = scores[0], float("inf"), scores[0]
    shifted = copy(day)
    for i in range(rounds):
        deficits = required[:, None] - np.cumsum(np.column_stack(paths), axis=0)
        master = linprog(-np.array(scores), A_ub=deficits, b_ub=np.zeros(n),
                         A_eq=np.ones((1, len(paths))), b_eq=[1.], method="highs")
        if not master.success:
            raise RuntimeError(master.message)
        mix = float(-master.fun)
        price = np.maximum(0., -master.ineqlin.marginals)
        shifted.result = day.result + np.cumsum(price[::-1])[::-1]
        path = oracle(shifted, delay, rate)
        score = account(day, path, rate)["net"]
        bound = score + float(price @ (np.cumsum(path) - required))
        upper = min(upper, bound)
        witness = trim_pauses(path)
        if (np.cumsum(witness) < required).any() or not witness[:delay].all():
            raise ArithmeticError("Invalid quota witness")
        lower = max(lower, account(day, witness, rate)["net"])
        if upper < max(lower, mix) - 1e-6:
            raise ArithmeticError("Inconsistent participation bounds")
        if upper - mix <= 1e-6 or any(np.array_equal(path, p) for p in paths):
            break
        paths.append(path)
        scores.append(score)
    return {"feasible_hindsight_usd": lower, "upper_usd": upper,
            "restricted_mixture_usd": mix, "mixture_gap_usd": upper - mix,
            "pricing_rounds": i + 1}


def training_rows(clock, day_end, delay, horizon, markout, earliest):
    """Keep whole horizons only, with every mark observed before the split."""
    last = np.arange(len(clock)) + delay + horizon - 1
    return ((clock >= earliest) & (last < len(clock))
            & (clock[np.minimum(last, len(clock) - 1)] + markout < day_end))


def evaluate(day, fitted, threshold, delay, rate):
    dollars = fitted.predict(day.x) * day.capital / 1e4
    if not np.isfinite(dollars).all():
        raise ValueError("nonfinite prediction")
    signals = {
        "volatility": np.where(day.volatility > threshold, -1, 1),
        "ridge": np.where(dollars < -day.switch_usd, -1, np.where(dollars > day.switch_usd, 1, 0)),
    }
    paths = {"always_in": np.ones(len(dollars), bool), "always_out": np.zeros(len(dollars), bool)}
    paths.update(single_paths(day, delay, rate))
    paths.update({name: exposure(s, delay) for name, s in signals.items()})
    paths["quota_calendar"] = quota_path(day.switch_usd, delay, 25)
    paths["quota_ridge"] = quota_path(day.switch_usd, delay, 25, dollars)
    paths["oracle"] = oracle(day, delay, rate)
    rows = {name: account(day, path, rate) for name, path in paths.items()}
    for name, row in rows.items():
        row["vs_in"] = row["net"] - rows["always_in"]["net"]
        row["vs_exit_first"] = row["net"] - rows["exit_first"]["net"]
        row["gap_to_oracle"] = rows["oracle"]["net"] - row["net"]
        if name != "always_out" and row["gap_to_oracle"] < -1e-7:
            raise ValueError("feasible path exceeds optimum")
        if name in ("quota_calendar", "quota_ridge"):
            prefix = np.arange(1, len(dollars) + 1)
            active = np.cumsum(paths[name])
            if (5 * active < 4 * prefix).any():
                raise ValueError("participation floor violated")
            row["min_prefix_fraction_in"] = float((active / prefix).min())
            row["vs_calendar"] = row["net"] - rows["quota_calendar"]["net"]
        if name in signals:
            # Keep the commands fixed. Only their arrival or realized bill changes.
            for d in (1, 3):
                row[f"net_delay_{d}"] = account(day, exposure(signals[name], d), rate)["net"]
            for factor in (0, 2, 5):
                row[f"net_gas_{factor}x"] = row["net"] + (1 - factor) * row["gas"]
    return rows


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    # The upstream scripts use bare imports. Load them only in this dedicated CLI process.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(LP))
    import collect
    import model
    import pool

    if any(Path(m.__file__).resolve().parent != LP for m in (collect, model, pool)):
        raise RuntimeError("Use a fresh process for python -B -m research.lp_study")
    spec = collect.PROTOCOL
    dec = spec["decision"]
    delay, horizon = dec["effective_blocks_later"], dec["horizon_blocks"]
    mark, wait = spec["accounting"]["markout_seconds"], dec["information_seconds_after_block"]
    if (delay, horizon, mark, wait) != (2, 25, 12, 4):
        raise ValueError("unexpected change to the timing protocol")
    rate = dec["rebalance_cost_bp"] / 1e4
    names = [d.date().isoformat() for d in DATES]
    event_paths = [LP / "cache/main" / f"{s}.json.gz" for s in ["dev-start", *names]]
    quote_paths = [LP / "cache/binance" / f"{s}.npz" for s in names]
    sources = [Path(__file__).resolve(), pool.program("replay"),
               *(LP / f for f in ("collect.py", "model.py", "pool.py", "protocol.json",
                                  "cpp/replay.cpp", "cpp/pool.hpp", "cpp/u256.hpp"))]
    files = sources + event_paths + quote_paths
    hashes = {str(p.relative_to(HERE.parent).as_posix()): digest(p) for p in files}
    start, *content = map(collect.read, event_paths)
    prev = start["block"] + 1
    for c in content:
        if c["first_block"] != prev or len(c["base_fee"]) != c["end_block"] - prev:
            raise ValueError("missing blocks or gas data")
        prev = c["end_block"]
        if any(e[3] == "protocol" for e in c["events"]):
            raise ValueError("this fixed prefix assumes no changes to protocol fees")
    definition = spec["pools"]["main"]
    steps, _, counts = pool.replay(definition, start, content)
    if counts["swaps"] != sum(e[3] == "swap" for c in content for e in c["events"]):
        raise ValueError("incomplete replay")
    first = int(DATES[0].timestamp())
    bars = []
    for i, p in enumerate(quote_paths):
        with np.load(p) as data:
            seconds = first + 86400 * i + np.arange(1, 86401)
            if not np.array_equal(data["second"], seconds):
                raise ValueError(f"missing or misdated closes in {p.name}")
            bars.append(data["rows"])
    bars = np.concatenate(bars)
    if not np.isfinite(bars).all() or (bars[:, 0] <= 0).any():
        raise ValueError("invalid quotes")
    seconds = first + np.arange(1, len(bars) + 1)
    train_x, train_y, audit, daily, bounds = [], [], {}, {}, {}
    for i, (name, c) in enumerate(zip(names, content)):
        begin = first + i * 86400
        end = begin + 86400
        mask = (steps["block"] >= c["first_block"]) & (steps["block"] < c["end_block"])
        trades = {k: v[mask] for k, v in steps.items()}
        clock = model.block_times(c, begin)
        # Independent conservative time floor from the UTC boundary and earlier events only.
        known = {e[0]: e[2] for e in c["events"]}
        floor = begin - 12
        for b, t in enumerate(clock, start=c["first_block"]):
            floor = known.get(b, floor + 12)
            if t != floor or t >= end:
                raise ValueError("block clock has a future dependency or invalid UTC date")
        if trades["time"].max() + mark > seconds[-1]:
            raise ValueError("markout requires a bar beyond the fixed sample")
        subset = slice(max(0, begin - first - HOURS_WARMUP_S), end - first + mark)
        sec, rows = seconds[subset], bars[subset]

        def build(values):
            return model.Day(name, begin, definition, c, trades, (sec, values), start["fee_protocol"], [])

        day = build(rows)
        # Ignore the last two commands (no effect before reset). All other decision
        # prices must be the exact close available at the conservative as-of time.
        now = clock[:-delay] + wait
        if not np.array_equal(day.price[:-delay], bars[now - first - 1, 0]):
            raise ValueError("decision prices do not match the as-of clock")
        mid = len(clock) // 2
        changed = rows.copy()
        changed[sec > clock[mid] + wait, 0] *= 1.10
        other = build(changed)
        if not np.array_equal(day.x[:mid + 1], other.x[:mid + 1]) or np.array_equal(day.x, other.x):
            raise ValueError("future quote shock failed")
        record = audit[name] = dict(blocks=len(clock), steps=int(mask.sum()),
                                    first_event_offset_s=int(c["events"][0][2] - begin),
                                    first_quote_age_s=int(now[0] - sec[np.searchsorted(sec, now[0], side="right") - 1]),
                                    prefix_rows_unchanged_after_shock=mid + 1)
        if i < FIT_DAYS:
            keep = training_rows(clock, end, delay, horizon, mark, first + HOURS_WARMUP_S)
            if (keep & ~day.complete).any():
                raise ValueError("incomplete label")
            train_x.append(day.x[keep])
            train_y.append(day.y[keep])
            last = np.flatnonzero(keep)[-1] + delay + horizon - 1
            record.update(fit_rows=int(keep.sum()), last_label_utc=datetime.fromtimestamp(
                int(clock[last]) + mark, UTC).isoformat())
            if i == FIT_DAYS - 1:
                x = np.concatenate(train_x)
                fitted = model.Ridge(PENALTY).fit(x, np.concatenate(train_y))
                threshold = float(np.quantile(x[:, model.FEATURES.index("volatility_10m")], VOL_Q))
        else:
            daily[name] = evaluate(day, fitted, threshold, delay, rate)
            bounds[name] = participation_bounds(day, delay, rate)
            print(name, bounds[name], flush=True)
            for k in ("quota_ridge", "quota_calendar", "always_in"):
                if daily[name][k]["net"] > bounds[name]["upper_usd"] + 1e-6:
                    raise ArithmeticError("A feasible policy exceeded the quota bound")

    means = {policy: {k: float(np.mean([d[policy][k] for d in daily.values()])) for k in row}
             for policy, row in daily[names[-1]].items()}
    result = {
        "scope": "Exploratory development prefix only. USD markouts on historical flow, daily reset, no terminal charge.",
        "fit": names[:FIT_DAYS], "evaluation": names[FIT_DAYS:],
        "exploratory_quota": {
            "scope": "Secondary scenarios chosen after inspecting the original four evaluation days. No benchmark is a trading recommendation.",
            "minimum_fraction_in_each_prefix": 0.8, "absence_blocks": 25, "minimum_blocks_in_between": 1,
            "bounds_by_day": bounds,
            "bound_scope": "Hindsight subject to prefix uptime and delay only. Pause lengths are free. The mixture relaxes prefix constraints in expectation.",
            "rule": "One credit per committed inside block, four spent per outside block. Reserve 100 before a pause. UTC reset cuts off any remaining absence.",
            "quota_calendar": "Leave at the first eligible block after each reserve accrues.",
            "quota_ridge": "Leave only when the 25-block USD forecast is below minus twice the current gas estimate.",
            "costs": "Realized switch gas at each effective block and rebalance on actual return. No lookahead to day length."
        },
        "settings": dict(pool=definition, position=spec["position"], decision=dec, markout_seconds=mark,
                         opening_fee_protocol=start["fee_protocol"], ridge_penalty=PENALTY, features=model.FEATURES,
                         volatility_quantile=VOL_Q, volatility_threshold=threshold, first_warmup_s=HOURS_WARMUP_S),
        "notes": [
            "Daily active paths start in. The oracle knows the future but must stay in for two blocks.",
            "exit_first leaves as soon as the delay permits, pays gas and remains out.",
            "best_single_exit and best_single_pause use hindsight. Each may stay in or leave once. Only a pause returns.",
            "Gas stress and delay changes replay the same causal commands. Gross excludes both switching costs.",
            "Fees use historical share dilution. No impact, passive inventory revaluation or cross-day re-entry expense.",
            "Eventless blocks use conservative times. Replay checks individual swaps, without a separate end-state snapshot.",
            "Four exploratory dates cannot establish out-of-sample performance."
        ],
        "replay": {k: v for k, v in counts.items() if not k.endswith("_us")},
        "checks": audit, "daily_usd": daily, "mean_daily_usd": means,
        "sha256": hashes, "python": sys.version.split()[0], "numpy": np.__version__,
    }
    if any(digest(p) != hashes[p.relative_to(HERE.parent).as_posix()] for p in files):
        raise RuntimeError("inputs changed during analysis, rerun with stable data and code")
    target = HERE / "results/liquidity.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(means, indent=2))


if __name__ == "__main__":
    main()
