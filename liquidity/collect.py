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
