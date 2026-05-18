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
        papers = json.loads(evidence.SOURCES.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(papers), 6)
        for field in ("id", "url"):
            self.assertEqual(len(papers), len({p[field] for p in papers}))
        for p in papers:
            with self.subTest(paper=p["id"]):
                self.assertTrue(p["url"].startswith("https://"))
                self.assertIsInstance(p["year"], int)
