"""Guards for the tolerance branches of the report's pull-request block.

Review findings 16c0e15059281eba053392cf5c5304f79da63a98301da4908bb5a3e716058b3f and
9088fb64e25eb21dfb1acbccd9bede12159d191a78eab871ac25ac1fa6571f8c: the three ``isinstance``
skips in ``report._pull_requests`` and the two sort-key fallbacks in ``report._pr_sort_key``
(src/sofa/report.py:39-100) promise that one malformed cached row cannot raise out of the
status report. No case executed those branches, so an edit deleting one would leave the suite
green. Each case below runs one branch and fails if that branch goes away.

The malformed-metadata shapes are checked against ``report._pull_requests`` directly, not
through ``report.build``: ``build`` reads ``metadata["sofa"]`` for every row before the
pull-request pass, so it already raises on a non-mapping row or a string ``sofa`` value
(filed as a separate defect). These guards pin the promise the pull-request code itself makes.

The cases live here, not in tests/sofa/test_report_pull_requests_guard.py: that module is
protected, so it is not edited to widen coverage.
"""

import tempfile
import unittest
from pathlib import Path

from sofa import report


def build_over(issues):
    """A report over a fake store, mirroring the Store at tests/sofa/test_report.py:58."""
    class Store:
        def list(self, **kw):
            return issues

        def ready(self, **kw):
            return []

    with tempfile.TemporaryDirectory() as tmp:
        return report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")


def pr(number, state, updated_at):
    """One local pull_request record: the shape the steps cache from the forge."""
    return {"number": number, "state": state, "updated_at": updated_at}


def shown(issues):
    return [record["id"] for record in report._pull_requests(issues)]


class PullRequestToleranceGuards(unittest.TestCase):
    def test_a_store_row_that_is_not_a_mapping_is_skipped(self):
        """src/sofa/report.py:76-79: a non-mapping row is skipped, the well-formed row survives."""
        issues = [
            "not-a-row",
            None,
            ["also", "not", "a", "row"],
            {"id": "sofa-good-row", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(31, "in_review",
                                                      "2026-12-02T09:00:00+00:00")}}},
        ]
        self.assertEqual(shown(issues), ["sofa-good-row"])

    def test_sofa_metadata_that_is_not_a_mapping_is_skipped(self):
        """src/sofa/report.py:83-86: a string or list where the sofa mapping belongs is skipped."""
        issues = [
            {"id": "sofa-meta-string", "status": "open", "labels": [],
             "metadata": {"sofa": "broken"}},
            {"id": "sofa-meta-list", "status": "open", "labels": [],
             "metadata": {"sofa": ["broken"]}},
            {"id": "sofa-good-meta", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(32, "gated",
                                                      "2026-12-03T09:00:00+00:00")}}},
        ]
        self.assertEqual(shown(issues), ["sofa-good-meta"])

    def test_a_pull_request_value_that_is_not_a_mapping_is_skipped(self):
        """src/sofa/report.py:87-89: a non-mapping pull_request record is skipped, not rendered."""
        issues = [
            {"id": "sofa-pr-string", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": "nope"}}},
            {"id": "sofa-pr-list", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": [33, "in_review"]}}},
            {"id": "sofa-good-pr", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(34, "abandoned",
                                                      "2026-12-04T09:00:00+00:00")}}},
        ]
        self.assertEqual(shown(issues), ["sofa-good-pr"])

    def test_an_empty_or_unparsable_updated_at_sorts_last_without_raising(self):
        """src/sofa/report.py:41-55: an empty stamp and one datetime rejects both sort after the
        parseable stamps, keep a stable order, and render still completes."""
        issues = [
            {"id": "sofa-bad-stamp", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(41, "in_review", "not-a-date")}}},
            {"id": "sofa-dated", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(42, "in_review",
                                                      "2026-12-02T09:00:00+00:00")}}},
            {"id": "sofa-empty-stamp", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(43, "in_review", "")}}},
        ]
        data = build_over(issues)
        self.assertEqual([p["id"] for p in data["pull_requests"]],
                         ["sofa-dated", "sofa-empty-stamp", "sofa-bad-stamp"])
        # The bad rows are the PR block's only malformed input, so the report's other figures
        # must still be the ones the store holds: one bad stamp blanks nothing.
        self.assertEqual(data["issues"], 3)
        self.assertEqual(data["internal"]["failed_work"], 0)
        text = report.render(data)
        self.assertIn("PULL REQUESTS", text)
        self.assertIn("sofa-bad-stamp", text)
        self.assertIn("sofa-empty-stamp", text)


if __name__ == "__main__":
    unittest.main()
