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
