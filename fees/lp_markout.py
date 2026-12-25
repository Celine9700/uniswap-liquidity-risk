"""Do Uniswap liquidity providers lose to better-informed traders?

Values every swap in the Ethereum USDC/WETH 0.05% pool at the Binance ETHUSDC
price some seconds later. Standard library only, read-only public data.
Usage: python lp_markout.py 2026-11-14 2026-11-17 2026-11-19
"""
import csv, io, json, statistics, sys, time, urllib.error, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path

RPC = "https://eth.drpc.org"
POOL = "0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640"  # token0 USDC (6 decimals), token1 WETH (18)
SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
FEE = 0.0005
HORIZONS = [0, 12, 60, 300]


def rpc(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for attempt in range(6):
        try:
            req = urllib.request.Request(RPC, body, {"content-type": "application/json", "user-agent": "research-script"})
            reply = json.load(urllib.request.urlopen(req, timeout=60))
            if reply.get("result") is not None:
                return reply["result"]
            error = reply
        except urllib.error.HTTPError as e:
            error = e.code, e.read()[:200]
        except OSError as e:
            error = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(error)


def block_time(n):
    return int(rpc("eth_getBlockByNumber", hex(n), False)["timestamp"], 16)


def first_block_at(t):
    """First block with timestamp >= t. Slots last 12 s and some are missed."""
    n = int(rpc("eth_blockNumber"), 16)
    x = block_time(n)
    for _ in range(50):
        if x >= t and block_time(n - 1) < t:
            return n
        step = int((t - x) / 12)
        n += step or (1 if x < t else -1)
        x = block_time(n)
    raise RuntimeError("block search did not converge")


def signed(word):
    v = int(word, 16)
    return v - (1 << 256) if v >> 255 else v


def decode(data):
    """(USDC received by pool, WETH received by pool, pool price after the swap in USDC per ETH)."""
    w = [data[2 + 64 * i: 66 + 64 * i] for i in range(3)]
    return signed(w[0]) / 1e6, signed(w[1]) / 1e18, 1e12 / (int(w[2], 16) / 2**96) ** 2


def prices(day):
    url = f"https://data.binance.vision/data/spot/daily/klines/ETHUSDC/1s/ETHUSDC-1s-{day}.zip"
    z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=60).read()))
    # Key is the second the bar closes, so a price is never used before it existed.
    return {int(r[0]) // 1_000_000 + 1: float(r[4]) for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0])))}


def measure(day):
    start = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
    b0, b1 = first_block_at(start), first_block_at(start + 86400)
    px = prices(day)
    # slot0 field 6 packs the protocol's fee fraction as 1/n for each token. 0 means it takes nothing.
    packed = int(rpc("eth_call", {"to": POOL, "data": "0x3850c7bd"}, hex(b0))[2 + 64 * 5: 2 + 64 * 6], 16)
    cut = [1 / n if n else 0 for n in (packed % 16, packed >> 4)]
    logs = []
    for b in range(b0, b1, 100):  # the free endpoint rejects much wider ranges
        logs += rpc("eth_getLogs", {"address": POOL, "topics": [SWAP], "fromBlock": hex(b), "toBlock": hex(min(b + 100, b1) - 1)})
    gross, volume, fees, protocol, used, gaps = dict.fromkeys(HORIZONS, 0.0), 0.0, 0.0, 0.0, 0, []
    for log in logs:
        usdc, weth, pool_price = decode(log["data"])
        t = int(log["blockTimestamp"], 16)
        marks = [px.get(t + h) for h in HORIZONS]
        if None in marks:  # Use the same swaps at every horizon, even near midnight.
            continue
        used += 1
        volume += abs(usdc)
        fee = FEE * (usdc if usdc > 0 else weth * marks[0])
        fees += fee
        protocol += fee * cut[0 if usdc > 0 else 1]
        gaps.append(abs(pool_price / marks[0] - 1) * 1e4)
        # The swap amounts already include the fee. We only subtract the protocol's share.
        for h, p in zip(HORIZONS, marks):
            gross[h] += usdc + weth * p
    return {"day": day, "blocks": b1 - b0, "swaps": len(logs), "used": used, "volume_usd": round(volume),
            "fee_bp": round(fees / volume * 1e4, 3), "protocol_cut_bp": round(protocol / volume * 1e4, 3), "median_abs_pool_vs_binance_bp": round(statistics.median(gaps), 3),
            "lp_result_after_fees_bp": {str(h): round((v - protocol) / volume * 1e4, 3) for h, v in gross.items()}}


def self_check():
    word = lambda v: f"{v % (1 << 256):064x}"
    # A trader pays 2,000 USDC and takes 1 WETH while the pool price is 2,000.
    root = int((1e12 / 2000) ** 0.5 * 2**96)
    usdc, weth, price = decode("0x" + word(2000 * 10**6) + word(-(10**18)) + word(root))
    assert (usdc, weth) == (2000, -1) and abs(price - 2000) < 1e-6
    assert usdc + weth * 2010 == -10  # price rises after the trader buys, so the pool loses


if __name__ == "__main__":
    self_check()
    results = []
    for d in sys.argv[1:]:
        results.append(measure(d))
        print(json.dumps(results[-1]), flush=True)
    if results:
        Path(__file__).with_name("results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
