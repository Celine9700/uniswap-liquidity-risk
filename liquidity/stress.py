"""Can a vault pay its withdrawals when the price falls and the pool it sells into empties?

  python stress.py        run every scenario in stress.json and write reports/stress.json

Trades use the exact pool arithmetic of the replay. The vault and the shocks are invented.
"""
import itertools
import json
from math import isqrt
import subprocess
import sys

import collect
import pool

SCENARIOS = json.loads((collect.HERE / "stress.json").read_text(encoding="utf-8"))
SAMPLE = collect.HERE / "tests" / "sample.json.gz"
USDC, ETH = 10**6, 10**18


def root_at(price):
    """The pool's square-root price for an ETH price in dollars. It rises as ETH falls."""
    return isqrt(round(10**12 * 2**64 / price) << 128)


def price_at(root):
    return 1e12 / (root / 2**96) ** 2


class Pool:
    """A running copy of the C++ pool that can be asked to trade."""

    def __init__(self, state, definition=collect.PROTOCOL["pools"]["main"]):
        self.process = subprocess.Popen([pool.program("quote")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.root = int(state["sqrt_price"])
        self.ask(f"pool {definition['fee_ppm']} {definition['tick_spacing']} {state['sqrt_price']} {state['tick']} {state['liquidity']}")
        for tick, net, gross in state["ticks"]:
            self.process.stdin.write(f"tick {tick} {net} {gross}\n")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.stdin.close()
        self.process.wait()
        self.process.stdout.close()

    def ask(self, line):
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        reply = self.process.stdout.readline().strip()
        if not reply or reply.startswith("error"):
            raise RuntimeError(reply or "the pool program stopped")
        return reply

    def trade(self, line):
        paid, got, root, _ = map(int, self.ask(line).split())
        self.root = root
        return paid, got

    def keep_depth(self, share):
        self.ask(f"depth {round(share * 1e6)}")

    def move(self, price):
        self.trade(f"move {root_at(price)}")

    def sell_eth(self, want_usdc, have_eth, lowest):
        """Sell ETH until `want_usdc` is raised, the ETH runs out or the pool price reaches `lowest`. Raw units."""
        limit = max(root_at(lowest), self.root)
        if want_usdc <= 0 or have_eth <= 0:
            return 0, 0
        before = self.root
        paid, got = self.trade(f"out 0 {want_usdc} {limit}")
        if paid > have_eth:  # not enough ETH for that, so sell all of it
            self.ask("undo")
            self.root = before
            paid, got = self.trade(f"in 0 {have_eth} {limit}")
        return paid, got


def withdraw(state, share, change, depth, method, stale_oracle, recovery, further_fall):
    """One request, start to finish. Dollar amounts are floats, trades are exact integers."""
    v, gas = SCENARIOS["vault"], SCENARIOS["gas"]
    sales, gap = SCENARIOS["methods"][method]["sales"], SCENARIOS["methods"][method]["minutes_between"]
    old = price_at(int(state["sqrt_price"]))
    outside = start = old * (1 + change)
    cash, eth = round(v["value_usd"] * v["cash_share"] * USDC), round(v["value_usd"] * (1 - v["cash_share"]) / old * ETH)
    true_value = cash / USDC + eth / ETH * start
    owed = share * (cash / USDC + eth / ETH * (old if stale_oracle else start))
    from_cash = min(cash, round(owed * USDC))
    left, cash = round(owed * USDC) - from_cash, cash - from_cash
    raised = sold = gas_usd = lost = 0.0
    finished, made = 0, 0
    with Pool(state) as p:
        p.keep_depth(depth)
        p.move(outside)
        for i in range(sales):
            if left <= 0 or eth <= 0:
                break
            if i:  # the outside price moves, and arbitrage closes part of the gap
                outside = start * (1 + further_fall * i / (sales - 1))
                now = price_at(p.root)
                p.move(now + recovery * (outside - now))
            want = -(-left // (sales - i))
            paid, got = p.sell_eth(want, eth, outside * (1 - SCENARIOS["slippage_limit"]))
            if paid == 0:
                continue
            made += 1
            gas_usd += gas["units_per_sale"] * gas["gwei"] * 1e-9 * outside
            eth, left = eth - paid, left - got
            raised, sold = raised + got / USDC, sold + paid / ETH
            lost += paid / ETH * outside - got / USDC
            finished = i * gap
    paid_out = owed - left / USDC
    # Those who stay hold what is left, valued for both methods at the price an hour later.
    # Compare with their share of the vault if nobody had left.
    outside = start * (1 + further_fall)
    kept = cash / USDC + eth / ETH * outside - gas_usd
    fair = (1 - share) * (v["value_usd"] * v["cash_share"] + v["value_usd"] * (1 - v["cash_share"]) / old * outside)
    debt = left / USDC
    return {"withdrawn_share": share, "eth_price_change": change, "pool_depth_kept": depth, "method": method, "stale_oracle": stale_oracle,
            "recovery": recovery, "further_fall": further_fall, "owed_usd": owed, "paid_usd": paid_out, "shortfall_usd": debt,
            "paid_share": paid_out / owed, "from_cash_usd": from_cash / USDC, "eth_sold": sold, "raised_usd": raised,
            "sale_cost_usd": lost, "sale_cost_bp": 1e4 * lost / (raised + lost) if raised else 0.0, "gas_usd": gas_usd, "sales": made,
            "minutes_to_last_sale": finished, "value_before_usd": true_value,
            "stayers_gain_usd": kept - debt - fair}  # the unpaid part is still owed, so it is not theirs


def grid():
    s = SCENARIOS
    for share, change, depth, method in itertools.product(s["withdrawn_share"], s["eth_price_change"], s["pool_depth_kept"], s["methods"]):
        yield "grid", (share, change, depth, method), s["base"]
    case = tuple(s["extra"]["case"][k] for k in ("withdrawn_share", "eth_price_change", "pool_depth_kept"))
    for name, changes in {"base": {}, **s["extra"]["changes"]}.items():
        for method in s["methods"]:
            yield name, (*case, method), s["base"] | changes


def main():
    sample = collect.read(SAMPLE)
    state = sample["state"]
    rows = [{"case": name} | withdraw(state, *where, **options) for name, where, options in grid()]
    report = {"status": SCENARIOS["status"], "block": state["block"], "date": sample["date"], "eth_price_usd": price_at(int(state["sqrt_price"])), "rows": rows}
    (collect.HERE / "reports" / "stress.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"ETH {report['eth_price_usd']:.2f} at block {state['block']}")
    for r in rows:
        print(f"{r['case'][:22]:22} out {r['withdrawn_share']:.0%} price {r['eth_price_change']:+.0%} depth {r['pool_depth_kept']:.0%} {r['method']:8}"
              f" owed {r['owed_usd'] / 1e6:6.2f}m paid {r['paid_share']:7.2%} cost {r['sale_cost_bp']:6.1f} bp  gas {r['gas_usd']:5.0f}"
              f"  {r['minutes_to_last_sale']:3} min  stayers {r['stayers_gain_usd'] / 1e3:+9.1f}k")


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    main()
