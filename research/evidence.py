"""Search curated paper summaries locally. No downloads, API calls or generated claims.

    python -m research.evidence "passive active markouts" --topic liquidity --limit 3
    python -m research.evidence "exit and re-entry" --topic liquidity --json

Each passage distinguishes the paper's evidence from our application to this
project. BM25 scores rank lexical matches within this set only.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re


SOURCES = Path(__file__).with_name("sources.json")
TOPICS = ("liquidity", "methods")
