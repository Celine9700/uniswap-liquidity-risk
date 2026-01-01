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
