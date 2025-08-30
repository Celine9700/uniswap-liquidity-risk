"""Drive the C++ pool replay and return its trades as arrays."""
import subprocess
import tempfile

import numpy as np

import collect

STEP = "block time swap zero_for_one price_from price_to liquidity amount_in amount_out fee".split()


def program(name):
    for candidate in (collect.HERE / "build" / f"{name}.exe", collect.HERE / "build" / name):
        if candidate.exists():
            return candidate
