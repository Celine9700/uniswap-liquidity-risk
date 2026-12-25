"""Download pool events, pool state and gas prices from a public Ethereum endpoint.

Usage: python collect.py main dev | main holdout | transfer holdout
Finished days are cached, so an interrupted run continues where it stopped.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import gzip
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"
PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
RPC = "https://rpc.mevblocker.io"  # events, gas prices and old state
BLOCKS = "https://cloudflare-eth.com"  # block headers, which the first endpoint serves unreliably
TICK_LENS = "0xbfd8137f7d1516D3ea5cA83523914859ec47F573"
SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
MINT = "0x7a53080ba414158be7ec69b987b5fb7d07dee101fe85488f0853ae16239d0bde"
BURN = "0x0c396cd989a39f4459b5fa1aed6a9a8dcdbc45908acfd67e028cd568da98982c"
SET_PROTOCOL_FEE = "0x973d8d92bb299f4af6ce49b52a8adb85ae46b9f214c4c4fc06ac77401237b133"
MAX_TICK = 887272
RANGE = 1000


def rpc(method, *params):
    return rpc_batch([(method, params)])[0]


def rpc_batch(calls):
    """Send several calls in one request and return their results in order."""
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]).encode()
    for attempt in range(12):
        try:
            url = BLOCKS if calls[0][0].startswith("eth_getBlock") else RPC
            request = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "research-script"})
            reply = json.load(urllib.request.urlopen(request, timeout=6 + 4 * attempt))
            results = {x["id"]: x.get("result") for x in reply} if isinstance(reply, list) else {}
            if all(results.get(i) is not None for i in range(len(calls))):
                return [results[i] for i in range(len(calls))]
            error = str(reply)[:300]
        except urllib.error.HTTPError as e:
            error = e.code, e.read()[:200]
        except (OSError, ValueError) as e:
            error = e
        time.sleep(min(30, 1 + 2 * attempt))
    raise RuntimeError(error)


def signed(word):
    v = int(word, 16)
    return v - (1 << 256) if v >> 255 else v


def words(data):
    return [data[i:i + 64] for i in range(2, len(data), 64)]


def block_time(n):
    return int(rpc("eth_getBlockByNumber", hex(n), False)["timestamp"], 16)


def first_block_at(t):
    n = int(rpc("eth_blockNumber"), 16)
    x = block_time(n)
    for _ in range(60):
        if x >= t and block_time(n - 1) < t:
            return n
        n += int((t - x) / 12) or (1 if x < t else -1)
        x = block_time(n)
    raise RuntimeError("block search did not converge")


def dates(split):
    first, last = (datetime.fromisoformat(d).replace(tzinfo=UTC) for d in PROTOCOL["dates_inclusive"][split])
    return [first + timedelta(i) for i in range((last - first).days + 1)]


def segment(name):
    """Consecutive days that share one starting state."""
    return dates("train") + dates("validation") if name == "dev" else dates("holdout")


def state(pool, block):
    """Price, liquidity, protocol fee and every [tick, net, gross liquidity], at the end of `block`."""
    address, spacing = pool["address"], pool["tick_spacing"]
    call = lambda to, data: rpc("eth_call", {"to": to, "data": data}, hex(block))
    slot = words(call(address, "0x3850c7bd"))
    encode = lambda v: f"{v % (1 << 256):064x}"

    def populated(reply):
        w = words(reply)
        rows = w[2:]
        if len(rows) != 3 * int(w[1], 16):
            raise ValueError("Unexpected tick data")
        return [[signed(rows[i]), str(signed(rows[i + 1])), str(int(rows[i + 2], 16))] for i in range(0, len(rows), 3)]
    span = range(-(MAX_TICK // spacing) // 256 - 1, MAX_TICK // spacing // 256 + 1)
    asks = [("eth_call", ({"to": TICK_LENS, "data": "0x351fb478" + encode(int(address, 16)) + encode(w)}, hex(block))) for w in span]
    ticks = sorted(row for i in range(0, len(asks), 50) for reply in rpc_batch(asks[i:i + 50]) for row in populated(reply))
    if sum(int(net) for _, net, _ in ticks):
        raise ValueError("Net liquidity over all ticks should be zero")
    return {"block": block, "sqrt_price": str(int(slot[0], 16)), "tick": signed(slot[1]), "fee_protocol": int(slot[5], 16),
            "liquidity": str(int(call(address, "0x1a686502"), 16)), "ticks": ticks}


def events(address, b0, b1):
    def part(b):
        return rpc("eth_getLogs", {"address": address, "topics": [[SWAP, MINT, BURN, SET_PROTOCOL_FEE]],
                                   "fromBlock": hex(b), "toBlock": hex(min(b + RANGE, b1) - 1)})
    with ThreadPoolExecutor(3) as workers:
        logs = [x for part_logs in workers.map(part, range(b0, b1, RANGE)) for x in part_logs]
    rows = []
    for x in logs:
        kind, w = x["topics"][0], words(x["data"])
        row = [int(x["blockNumber"], 16), int(x["logIndex"], 16), int(x["blockTimestamp"], 16)]
        if kind == SWAP:  # amount0, amount1, sqrt price, liquidity, tick
            row += ["swap", *(str(signed(v)) for v in w[:5])]
        elif kind == SET_PROTOCOL_FEE:
            row += ["protocol", str(int(w[2], 16) + 16 * int(w[3], 16))]
        else:  # lower tick, upper tick, liquidity
            amount = w[1] if kind == MINT else w[0]
            row += ["mint" if kind == MINT else "burn", str(signed(x["topics"][2])), str(signed(x["topics"][3])), str(int(amount, 16))]
        rows.append(row)
    if rows != sorted(rows, key=lambda r: r[:2]):
        raise ValueError("Events out of order")
    return rows


def base_fees(b0, b1):
    out = []
    while b0 < b1:
        n = min(1024, b1 - b0)
        part = rpc("eth_feeHistory", hex(n), hex(b0 + n - 1), [])
        if int(part["oldestBlock"], 16) != b0 or len(part["baseFeePerGas"]) < n:
            raise ValueError("Unexpected fee history")
        out += [int(v, 16) for v in part["baseFeePerGas"][:n]]
        b0 += n
    return out


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    with gzip.open(part, "wt", encoding="ascii") as f:
        json.dump(value, f, separators=(",", ":"))
    part.replace(path)


def read(path):
    with gzip.open(path, "rt", encoding="ascii") as f:
        return json.load(f)


def collect(pool_name, segment_name):
    pool, days = PROTOCOL["pools"][pool_name], segment(segment_name)
    folder = CACHE / pool_name
    for i, day in enumerate(days):
        path = folder / f"{day.date()}.json.gz"
        if path.exists():
            continue
        started = time.time()
        b0, b1 = (first_block_at(int((day + timedelta(k)).timestamp())) for k in (0, 1))
        rows = events(pool["address"], b0, b1)
        save(path, {"first_block": b0, "end_block": b1, "events": rows, "base_fee": base_fees(b0, b1)})
        print(pool_name, day.date(), len(rows), "events", round(time.time() - started), "s", flush=True)
    for label, day, side in (("start", days[0], "first_block"), ("end", days[-1], "end_block")):
        path = folder / f"{segment_name}-{label}.json.gz"
        if not path.exists():  # state just before the first event and just after the last
            save(path, state(pool, read(folder / f"{day.date()}.json.gz")[side] - 1))
            print(pool_name, segment_name, label, "state saved", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in PROTOCOL["pools"] or sys.argv[2] not in ("dev", "holdout"):
        raise SystemExit(__doc__)
    collect(*sys.argv[1:])
