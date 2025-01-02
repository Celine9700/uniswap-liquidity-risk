"""Do Uniswap liquidity providers lose to better-informed traders?

Values every swap in the Ethereum USDC/WETH 0.05% pool at the Binance ETHUSDC
price some seconds later. Standard library only, read-only public data.
Usage: python lp_markout.py 2026-11-14 2026-11-17 2026-11-19
"""
import csv, io, json, statistics, sys, time, urllib.error, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path

RPC = "https://eth.drpc.org"
