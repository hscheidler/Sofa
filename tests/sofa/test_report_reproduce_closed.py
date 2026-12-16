"""Regression guards for the reproduce count: closed entries must not be counted.

Added by the protect-tests step for task sofa-7dc5d2e782fe4b4e458def0dd3f69513,
before the change exists. The report's reproduce figure counted every entry whose
`next_step` metadata reads "reproduce", including entries already closed; closed
work must never appear in INTERNAL QUEUES. Each case below pins one promised
behaviour and carries the mutation recorded for it in the protect step result.
The implementing step may not edit this file.
"""

import tempfile
import unittest
from pathlib import Path

from sofa import report


def _entry(id, status, next_step):
    return {"id": id, "status": status, "labels": [],
            "metadata": {"sofa": {"source": {"path": "x"}, "next_step": next_step}}}


class _FakeStore:
    """A store whose list()/ready() replay the issues given at construction."""

    def __init__(self, issues):
        self._issues = issues

    def list(self, **kw):
        return list(self._issues)

    def ready(self, **kw):
        return []


def _build_over(issues):
    with tempfile.TemporaryDirectory() as tmp:
        return report.build(_FakeStore(issues), Path(tmp) / "ledger.db", tmp, "sofa")


class ReproduceClosedTests(unittest.TestCase):
    def test_closed_entry_with_stale_reproduce_metadata_is_not_counted(self):
        # C1: a closed entry can still carry next_step=reproduce (the close lagged the
        # metadata). Closed work must not appear in waiting.reproduce.
        data = _build_over([_entry("sofa-closed", "closed", "reproduce")])
        self.assertEqual(data["internal"]["reproduce"], 0)

    def test_open_entry_with_reproduce_metadata_is_counted(self):
        # C2: the closed-entry filter must not swallow live reproduce work.
        data = _build_over([_entry("sofa-open", "open", "reproduce")])
        self.assertEqual(data["internal"]["reproduce"], 1)

    def test_mixed_queue_counts_only_open_entry(self):
        # C3: one closed plus one open reproduce entry counts 1 — the closed one is
        # excluded, the open one still counted.
        data = _build_over([_entry("sofa-closed", "closed", "reproduce"),
                            _entry("sofa-open", "open", "reproduce")])
        self.assertEqual(data["internal"]["reproduce"], 1)

    def test_render_still_shows_reproduce_count(self):
        # C4: the rendered INTERNAL QUEUES line keeps the reproduce figure.
        data = _build_over([_entry("sofa-closed", "closed", "reproduce"),
                            _entry("sofa-open", "open", "reproduce")])
        self.assertIn("reproduce 1", report.render(data))


if __name__ == "__main__":
    unittest.main()
