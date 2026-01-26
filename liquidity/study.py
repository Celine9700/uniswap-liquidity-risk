"""Test whether a liquidity provider can gain by stepping aside.

  python study.py verify dev|holdout [transfer]   replay events, compare with the chain, save trades
  python study.py develop                         fit and choose settings on the development days
  python study.py freeze                          lock code, protocol, data and models
  python study.py holdout                         open the locked days, once
  python study.py secondary                       delay, markout, size and second-pool checks
"""
import csv
from datetime import UTC, datetime, timedelta
import hashlib
import io
import json
import pickle
import sys
import urllib.request
import zipfile

import numpy as np

import collect
import model
import pool

REPORTS = collect.HERE / "reports"
CACHE = collect.CACHE
PROTOCOL = collect.PROTOCOL
MODELS = CACHE / "models.pickle"


def save(name, value):
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read(name):
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def prices(day):
    """Second-by-second Binance ETHUSDC closes, indexed by the second at which each became known."""
    path = CACHE / "binance" / f"{day}.npz"
    if not path.exists():
        url = f"https://data.binance.vision/data/spot/daily/klines/ETHUSDC/1s/ETHUSDC-1s-{day}.zip"
        raw = urllib.request.urlopen(url, timeout=120).read()
        published = urllib.request.urlopen(url + ".CHECKSUM", timeout=60).read().split()[0].decode()
        if hashlib.sha256(raw).hexdigest() != published:
            raise ValueError(f"{url} does not match its checksum")
        z = zipfile.ZipFile(io.BytesIO(raw))
        rows = [(int(r[0]) // 1_000_000 + 1, float(r[4]), float(r[5]), float(r[9]))
                for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0])))]
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, second=np.array([r[0] for r in rows]), rows=np.array([r[1:] for r in rows]))
    with np.load(path) as z:
        return z["second"], z["rows"]


def verify(pool_name, segment):
    definition, days = PROTOCOL["pools"][pool_name], collect.segment(segment)
    folder = CACHE / pool_name
    start, end = (collect.read(folder / f"{segment}-{k}.json.gz") for k in ("start", "end"))
    content = pool.load(pool_name, days)
    for a, b in zip(content, content[1:]):
        if a["end_block"] != b["first_block"]:
            raise ValueError("Days are not contiguous")
    steps, final, counts = pool.replay(definition, start, content)
    wrong = pool.differences(final, end)
    if wrong:
        raise ValueError(f"The rebuilt pool differs from the chain: {wrong[:5]}")
    np.savez_compressed(folder / f"{segment}-steps.npz", **steps)
    report = {"pool": pool_name, "days": len(days), "blocks": content[-1]["end_block"] - content[0]["first_block"], **counts,
              "ticks_checked_against_chain": len(end["ticks"]), "differences": 0}
    save(f"replay-{pool_name}-{segment}.json", report)
    print(json.dumps(report))


def load(pool_name, segment, days=None, **options):
    everything = collect.segment(segment)
    start = collect.read(CACHE / pool_name / f"{segment}-start.json.gz")
    with np.load(CACHE / pool_name / f"{segment}-steps.npz") as z:
        steps = {k: z[k] for k in z.files}
    out, protocol_fee = [], start["fee_protocol"]
    for day in everything:
        content = collect.read(CACHE / pool_name / f"{day.date()}.json.gz")
        changes = [(e[0], e[1], int(e[4])) for e in content["events"] if e[3] == "protocol"]
        if days is None or day in days:
            before, today, after = (prices((day + timedelta(k)).date().isoformat()) for k in (-1, 0, 1))
            quotes = np.concatenate([before[0], today[0], after[0]]), np.concatenate([before[1], today[1], after[1]])
            chosen = (steps["block"] >= content["first_block"]) & (steps["block"] < content["end_block"])
            out.append(model.Day(day.date().isoformat(), int(day.timestamp()), PROTOCOL["pools"][pool_name], content,
                                 {k: v[chosen] for k, v in steps.items()}, quotes, protocol_fee, changes, **options))
        if changes:
            protocol_fee = changes[-1][2]
    return out


def fingerprint():
    files = ["protocol.json", "collect.py", "pool.py", "model.py", "study.py", "cpp/u256.hpp", "cpp/pool.hpp", "cpp/replay.cpp"]
    return {f: hashlib.sha256((collect.HERE / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in files}


def development_data():
    """Digests of the pool events, starting state and Binance prices behind the fitted models."""
    days = collect.segment("dev")
    around = [(d + timedelta(k)).date().isoformat() for d in (days[0], days[-1]) for k in (-1, 1)]
    names = sorted({d.date().isoformat() for d in days} | set(around))
    paths = [CACHE / "main" / f"{d.date()}.json.gz" for d in days] + [CACHE / "binance" / f"{n}.npz" for n in names]
    paths += [CACHE / "main" / f"dev-{n}" for n in ("start.json.gz", "end.json.gz", "steps.npz")]
    return {p.relative_to(CACHE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def develop():
    if (REPORTS / "frozen.json").exists():
        raise SystemExit("The study is frozen.")
    train, validation = (load("main", "dev", collect.dates(k)) for k in ("train", "validation"))
    chosen, log = model.choose(train, validation)
    report = {"trials": log, "settings": {k: v["setting"] for k, v in chosen.items()},
              "training": model.score(train, chosen), "validation": model.score(validation, chosen)}
    save("development.json", report)
    MODELS.write_bytes(pickle.dumps(chosen))
    show(report["validation"], "Validation, used for selection")


def freeze():
    if (REPORTS / "frozen.json").exists():
        raise SystemExit("Already frozen.")
    save("frozen.json", {"frozen_utc": datetime.now(UTC).isoformat(timespec="seconds"), "files": fingerprint(),
                         "development_data": development_data(), "models": hashlib.sha256(MODELS.read_bytes()).hexdigest(),
                         "baseline": model.better_baseline(read("development.json")["validation"])})


def frozen():
    if not (REPORTS / "frozen.json").exists():
        raise SystemExit("Freeze the study first.")
    lock = read("frozen.json")
    raw = MODELS.read_bytes()
    if lock["files"] != fingerprint() or lock["models"] != hashlib.sha256(raw).hexdigest():
        raise SystemExit("Code, protocol or models changed since the freeze.")
    return lock, pickle.loads(raw)  # a file this program wrote, checked against the lock


def holdout():
    lock, chosen = frozen()
    if (REPORTS / "holdout.json").exists():
        raise SystemExit("The holdout was already opened. It is evaluated once.")
    report = model.score(load("main", "holdout"), chosen)
    report["primary"] = model.primary(report, lock["baseline"])
    save("holdout.json", {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds"), **report})
    show(report, "Held-out days")
    print("  primary:", json.dumps(report["primary"]))


def secondary():
    lock, chosen = frozen()
    if not (REPORTS / "holdout.json").exists():
        raise SystemExit("Open the primary holdout result first.")
    p, d = PROTOCOL["position"]["capital_usd"], PROTOCOL["decision"]
    cases = {f"effective {k} blocks later": dict(effective=k) for k in d["effective_sensitivity"]}
    cases |= {f"valued after {k} s": dict(markout=k) for k in PROTOCOL["accounting"]["markout_sensitivity_seconds"]}
    cases |= {f"capital {c:,}": dict(capital=c) for c in (p // 10, p * 10)}
    out = {}
    for name, options in cases.items():
        out[name] = model.score(load("main", "holdout", **options), chosen)
        out[name]["primary"] = model.primary(out[name], lock["baseline"])
        print(name, out[name]["primary"], flush=True)
    out["second pool"] = model.score(load("transfer", "holdout"), chosen)
    out["second pool"]["primary"] = model.primary(out["second pool"], lock["baseline"])
    print("second pool", out["second pool"]["primary"])
    save("secondary.json", out)


def show(report, title):
    print(title, "- dollars per day")
    for name, r in report["policies"].items():
        print(f"  {name:16} {r['mean_usd']:9.2f}   worst day {r['worst_day_usd']:9.2f}   time in {r['share_in']:.2f}   "
              f"switches {r['switches_per_day']:.1f}   gas {r['gas_usd']:.2f}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) in (2, 3) and args[0] == "verify" and args[1] in ("dev", "holdout"):
        verify(args[2] if len(args) == 3 else "main", args[1])
    elif len(args) == 1 and args[0] in ("develop", "freeze", "holdout", "secondary"):
        globals()[args[0]]()
    else:
        raise SystemExit(__doc__)
