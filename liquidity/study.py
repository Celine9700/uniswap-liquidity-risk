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
