"""Offline checks on the citation index and retrieval interface."""
from contextlib import redirect_stdout
import io
import json
import math
import unittest
from unittest.mock import patch

from research import evidence


class EvidenceTests(unittest.TestCase):
    def test_citations_are_unique_and_complete(self):
