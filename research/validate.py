"""Verify local provenance and recheck the reported comparisons, without any downloads."""
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_hashes(root, files):
    for name, value in files.items():
        p = (root / name).resolve()
        require(p.is_relative_to(root), f"Unexpected file {p.name}")
        with p.open("rb") as f:
            actual = hashlib.file_digest(f, "sha256").hexdigest()
        require(value == actual, f"Changed input {name}")


def validate():
    lp = read(HERE / "results/liquidity.json")
    verify_hashes(HERE.parent, lp["sha256"])
    print("Input, source and binary hashes agree.")
    require(list(lp["daily_usd"]) == lp["evaluation"], "LP evaluation dates")
    for date, rows in lp["daily_usd"].items():
        b = lp["exploratory_quota"]["bounds_by_day"][date]
        require(max(b["feasible_hindsight_usd"], b["restricted_mixture_usd"]) <=
                b["upper_usd"] + 1e-6 <= rows["oracle"]["net"] + 2e-6, "Quota bounds")
        for policy, m in rows.items():
            require(abs(m["gross"] - m["gas"] - m["rebalance"] - m["net"]) < 1e-7, date)
            if policy != "always_out":
                require(m["net"] <= rows["oracle"]["net"] + 1e-7, date)
            if policy.startswith("quota"):
                require(m["min_prefix_fraction_in"] >= .8, "LP quota")
                require(m["net"] <= b["upper_usd"] + 1e-6, "Quota relaxation violated")
    for policy, mean in lp["mean_daily_usd"].items():
        for field, value in mean.items():
            raw = [d[policy][field] for d in lp["daily_usd"].values()]
            require(abs(np.mean(raw) - value) < 1e-7, f"{policy} {field}")
    print(len(lp["daily_usd"]), "days of LP accounting, participation, hindsight bounds and averages reconciled")


if __name__ == "__main__":
    validate()
