"""Drive the C++ pool replay and return its trades as arrays."""
import subprocess
import tempfile

import numpy as np

import collect

STEP = "block time swap zero_for_one price_from price_to liquidity amount_in amount_out fee".split()


def program(name):
    for candidate in (collect.HERE / "build" / f"{name}.exe", collect.HERE / "build" / name):
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Build first: cmake -S . -B build && cmake --build build")


def lines(pool, state, days):
    yield f"pool {pool['fee_ppm']} {pool['tick_spacing']} {state['sqrt_price']} {state['tick']} {state['liquidity']}\n"
    for tick, net, gross in state["ticks"]:
        yield f"tick {tick} {net} {gross}\n"
    for day in days:
        for block, _, time, kind, *values in day["events"]:
            if kind != "protocol":
                yield f"{kind} {block} {time} {' '.join(values)}\n"


def replay(pool, state, days):
    """Return (steps, final state, counts). Raises unless every trade is reproduced exactly."""
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out:
        for line in lines(pool, state, days):
            given.write(line.encode())
        given.seek(0)
        done = subprocess.run([program("replay")], stdin=given, stdout=out, stderr=subprocess.PIPE)
        if done.returncode:
            raise RuntimeError(done.stderr.decode())
        out.seek(0)
        rows, ticks, final, counts = [], [], None, None
        for raw in out:
            kind, *values = raw.decode().split()
            if kind == "step":
                rows.append(values)
            elif kind == "tick":
                ticks.append([int(values[0]), values[1], values[2]])
            elif kind == "state":
                final = {"sqrt_price": values[0], "tick": int(values[1]), "liquidity": values[2], "ticks": ticks}
            else:
                names = "swaps liquidity_changes steps exact_in exact_out price_limit".split()
                counts = dict(zip(names, map(int, values[:6]))) | {"median_us": float(values[6]), "p99_us": float(values[7])}
    table = np.array(rows, dtype=float).reshape(-1, len(STEP))
    steps = {n: table[:, i] for i, n in enumerate(STEP)}
    trades = np.array([(e[0], e[1]) for day in days for e in day["events"] if e[3] == "swap"], float).reshape(-1, 2)
    source = trades[steps["swap"].astype(int)]
    if (source[:, 0] != steps["block"]).any():
        raise ValueError("Replayed trades do not line up with their events")
    return steps | {"log_index": source[:, 1]}, final, counts


def differences(final, recorded):
    """Compare the rebuilt pool with the one stored on the blockchain."""
    wrong = [k for k in ("sqrt_price", "tick", "liquidity") if final[k] != recorded[k]]
    a, b = ({t: tuple(x) for t, *x in s["ticks"]} for s in (final, recorded))
    return wrong + [f"tick {t}" for t in sorted(a.keys() | b.keys()) if a.get(t) != b.get(t)]


def load(pool_name, days):
    return [collect.read(collect.CACHE / pool_name / f"{d.date()}.json.gz") for d in days]
