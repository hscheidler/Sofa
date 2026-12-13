"""Guards added by protect-tests for the context-management regression task.

C7 promises that the one-prompt OpenCode turn never enables automatic compaction and keeps every tool denied.
No collected case pinned that literal: tests/sofa/opencode_conformance.py is a conformance script that the
project's -p 'test_*.py' discovery never collects, so the shipped config had no live sensor.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ContextManagementGuardTest(unittest.TestCase):
    def test_opencode_compaction_stays_disabled(self):
        source = (ROOT / "src" / "sofa" / "opencode.py").read_text(encoding="utf-8")
        self.assertIn('"compaction": {"auto": False}', source)
        self.assertNotIn('"compaction": {"auto": True}', source)
        self.assertIn('"permission": {"*": "deny"}', source)
