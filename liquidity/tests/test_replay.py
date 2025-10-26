"""Real trades from the blockchain, kept as a small offline sample."""
import copy
from pathlib import Path

import pytest

import collect
import pool

SAMPLE = Path(__file__).with_name("sample.json.gz")


@pytest.fixture(scope="module")
def sample():
    return collect.read(SAMPLE)


def run(sample):
    return pool.replay(collect.PROTOCOL["pools"]["main"], sample["state"], [sample])


def test_every_real_trade_is_reproduced(sample):
    steps, final, counts = run(sample)
    trades = [e for e in sample["events"] if e[3] == "swap"]
    assert counts["swaps"] == len(trades) > 1000 and counts["liquidity_changes"] > 5
    assert counts["steps"] > counts["swaps"], "some trades should cross ticks"
    assert [final["sqrt_price"], final["liquidity"], str(final["tick"])] == trades[-1][6:9] or sample["events"][-1][3] != "swap"
    assert len(steps["block"]) == counts["steps"]


@pytest.mark.parametrize("field", [4, 5, 6, 7])
def test_one_changed_digit_is_noticed(sample, field):
    damaged = copy.deepcopy(sample)
    row = next(e for e in damaged["events"][500:] if e[3] == "swap")
    # One unit of price is 1/2**96. Two neighbouring prices can round to the same amounts, so move it by a part in 10**12.
    row[field] = str(int(row[field]) + (int(row[field]) // 10**12 if field == 6 else 1))
    with pytest.raises(RuntimeError, match="cannot reproduce"):
        run(damaged)


def test_a_missing_deposit_is_noticed(sample):
    damaged = copy.deepcopy(sample)
    where = next(i for i, e in enumerate(damaged["events"]) if e[3] == "mint" and int(e[4]) <= sample["state"]["tick"] < int(e[5]))
    del damaged["events"][where]
    with pytest.raises(RuntimeError, match="cannot reproduce"):
        run(damaged)
