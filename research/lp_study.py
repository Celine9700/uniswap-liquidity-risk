"""Offline LP switching experiment on a fixed development prefix.

Run from the repository root with python -B -m research.lp_study. Requires the
liquidity replay binary, main-pool dev-start and Sep 15–26 events and bars.
No collection, writes to the liquidity tree, model selection or holdout access.
"""
import hashlib
from copy import copy
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
