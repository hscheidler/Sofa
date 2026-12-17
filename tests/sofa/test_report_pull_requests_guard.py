"""Regression guards for the pull-requests block of the read-only status report.

Guard module for sofa-10cd9b95cdd7abd8e40a27132dd224bf ("Group open PRs by state
in report"). The report reads local pull-request metadata only — never the
network. These guards pin the promised contract of report.build()/render():

- build() returns ``pull_requests``: the local PR records bucketed ``in_review``,
  ``gated``, ``abandoned`` and ``parked_open``, sorted oldest ``updated_at``
  first, capped at 12 records.
- The local record lives at ``metadata["sofa"]["pull_request"]`` as
  ``{"number": <int>, "state": <"in_review"|"gated"|"abandoned">, "updated_at":
  <ISO timestamp>}``; ``gated`` is what the gate step caches while the human
  gate holds the PR. A parked item whose PR is not abandoned is ``parked_open``
  even without any further marker.
- render() shows a ``PULL REQUESTS`` block after FAILED WORK when at least one
  record exists, and output without PR metadata stays unchanged.
"""

import tempfile
import unittest
from collections import Counter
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


class PullRequestReportGuards(unittest.TestCase):
    def test_pull_requests_are_grouped_by_state_oldest_first(self):
        """c9: build() buckets the local PR records in_review/gated/abandoned/parked_open,
        sorts oldest ``updated_at`` first, caps at 12, and render() shows a PULL REQUESTS
        block after FAILED WORK."""
        issues = [
            {"id": "sofa-pr-parked", "status": "open",
             "labels": ["sofa:q-failed-work"],
             "metadata": {"sofa": {"next_step": "parked",
                                   "park_reason": "correction limit",
                                   "pull_request": pr(6, "in_review",
                                                      "2026-12-02T09:00:00+00:00")}}},
            {"id": "sofa-pr-gated", "status": "open", "labels": ["sofa:waiting"],
             "metadata": {"sofa": {"decision": {"state": "waiting"},
                                   "pull_request": pr(7, "gated",
                                                      "2026-12-03T09:00:00+00:00")}}},
            {"id": "sofa-pr-abandoned", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(8, "abandoned",
                                                      "2026-12-05T09:00:00+00:00")}}},
            {"id": "sofa-pr-review", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(4, "in_review",
                                                      "2026-12-08T09:00:00+00:00")}}},
        ]
        data = build_over(issues)
        self.assertEqual(Counter(p["state"] for p in data["pull_requests"]),
                         Counter({"in_review": 1, "gated": 1,
                                  "abandoned": 1, "parked_open": 1}))
        self.assertEqual([p["id"] for p in data["pull_requests"]],
                         ["sofa-pr-parked", "sofa-pr-gated",
                          "sofa-pr-abandoned", "sofa-pr-review"])
        text = report.render(data)
        self.assertIn("PULL REQUESTS", text)
        self.assertLess(text.index("FAILED WORK (parked"),
                        text.index("PULL REQUESTS"))

        # The cap: fourteen open PRs leave the twelve oldest, still oldest first.
        flooded = [{"id": "sofa-flood-%02d" % n, "status": "open", "labels": [],
                    "metadata": {"sofa": {"pull_request": pr(
                        n, "in_review", "2026-11-%02dT00:00:00+00:00" % n)}}}
                   for n in range(1, 15)]
        capped = build_over(flooded)
        self.assertEqual(len(capped["pull_requests"]), 12)
        self.assertEqual([p["id"] for p in capped["pull_requests"]],
                         ["sofa-flood-%02d" % n for n in range(1, 13)])

    def test_a_parked_pr_without_the_marker_is_reported_as_parked_still_open(self):
        """c10: a parked item whose pull_request record carries no abandoned marker is still
        an open PR: counted in the parked_open bucket, not hidden from the report."""
        issues = [{"id": "sofa-parked-pr", "status": "open",
                   "labels": ["sofa:q-failed-work"],
                   "metadata": {"sofa": {
                       "next_step": "parked",
                       "pull_request": pr(11, "in_review",
                                          "2026-12-04T09:00:00+00:00")}}}]
        data = build_over(issues)
        self.assertEqual(len(data["pull_requests"]), 1)
        record = data["pull_requests"][0]
        self.assertEqual(record["id"], "sofa-parked-pr")
        self.assertEqual(record["state"], "parked_open")
        self.assertIn("sofa-parked-pr", report.render(data))

    def test_a_parked_pr_whose_record_reads_abandoned_is_not_parked_open(self):
        """A parked item whose PR cache already reads ``abandoned`` stays in the abandoned bucket:
        the parked item's own state does not relabel a closed PR as still open."""
        issues = [{"id": "sofa-parked-abandoned", "status": "open",
                   "labels": ["sofa:q-failed-work"],
                   "metadata": {"sofa": {
                       "next_step": "parked",
                       "pull_request": pr(12, "abandoned",
                                          "2026-12-06T09:00:00+00:00")}}}]
        data = build_over(issues)
        self.assertEqual([(p["id"], p["state"]) for p in data["pull_requests"]],
                         [("sofa-parked-abandoned", "abandoned")])

    def test_a_closed_item_carrying_pr_metadata_is_not_reported(self):
        """The block lists open PRs only: a closed issue whose cached pull_request record survives
        must not appear in the payload or in the rendered block."""
        issues = [{"id": "sofa-closed-pr", "status": "closed", "labels": [],
                   "metadata": {"sofa": {"pull_request": pr(
                       13, "in_review", "2026-12-01T09:00:00+00:00")}}}]
        data = build_over(issues)
        self.assertNotIn("pull_requests", data)
        self.assertNotIn("sofa-closed-pr", report.render(data))

    def test_mixed_updated_at_renderings_still_order_by_instant(self):
        """Oldest first is oldest instant, not oldest string: ``09:00:00.5Z`` is later than
        ``09:00:00Z``, and an offset stamp orders by the instant it names."""
        issues = [
            {"id": "sofa-fraction", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(21, "in_review",
                                                      "2026-12-02T09:00:00.5Z")}}},
            {"id": "sofa-offset", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(22, "in_review",
                                                      "2026-12-03T00:30:00+02:00")}}},
            {"id": "sofa-whole", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(23, "in_review",
                                                      "2026-12-02T09:00:00Z")}}},
            {"id": "sofa-utc", "status": "open", "labels": [],
             "metadata": {"sofa": {"pull_request": pr(24, "in_review",
                                                      "2026-12-02T22:00:00+00:00")}}},
        ]
        data = build_over(issues)
        self.assertEqual([p["id"] for p in data["pull_requests"]],
                         ["sofa-whole", "sofa-fraction", "sofa-utc", "sofa-offset"])

    def test_a_record_without_a_number_renders_the_placeholder(self):
        """A malformed cached record must not print ``#None``: the block keeps the ``?``
        placeholder it declares for a missing pull-request number."""
        issues = [{"id": "sofa-no-number", "status": "open", "labels": [],
                   "metadata": {"sofa": {"pull_request": {
                       "state": "in_review",
                       "updated_at": "2026-12-02T09:00:00+00:00"}}}}]
        text = report.render(build_over(issues))
        self.assertIn("#?", text)
        self.assertNotIn("#None", text)

    def test_no_pull_requests_block_without_pr_metadata(self):
        """c3: without local PR metadata the report stays unchanged: no record, no PULL
        REQUESTS block, and the figures are the ones the store holds."""
        issues = [
            {"id": "sofa-plain", "status": "open", "labels": [],
             "metadata": {"sofa": {"next_step": "implement"}}},
            {"id": "sofa-closed", "status": "closed", "labels": [],
             "metadata": {"sofa": {"source": {"path": "internal"}}}},
        ]
        data = build_over(issues)
        # c3 pins the payload itself: with no PR metadata the key is absent, so a consumer
        # that fixes build()'s key set (the dashboard contract test) sees no change at all.
        self.assertNotIn("pull_requests", data)
        text = report.render(data)
        self.assertNotIn("PULL REQUESTS", text)
        self.assertEqual(data["internal"]["failed_work"], 0)
        self.assertNotIn("sofa-plain", text)

    def test_report_gains_no_network_call(self):
        """c15: report.py imports no HTTP or forge client: PR state comes from the local
        records only, so a network fetch cannot enter the report module."""
        source = Path(report.__file__).read_text(encoding="utf-8")
        for line in source.splitlines():
            stripped = line.strip()
            self.assertFalse(
                stripped.startswith(("import requests", "from requests",
                                     "import urllib", "from urllib", "import http",
                                     "from http", "import socket", "from socket",
                                     "import codeberg", "import gitea", "import github",
                                     "from .forge", "import forge")),
                "report gained a network import: " + stripped)
        self.assertNotIn("urlopen(", source)


class OutcomeDedupeCarveOutGuards(unittest.TestCase):
    """Pins the 'other work class' carve-out in report.outcome() (review finding
    5ee0306b4aa5b353f6965e4fac21c1e3b9d57714a606f600ed625e1479602110). The carve-out is the dedupe
    *decision* ``unique``, never the mere presence of dedupe metadata, so a genuine duplicate close of an
    other-class item still categorizes as ``duplicate``."""

    def test_a_duplicate_decision_close_on_other_work_still_reads_duplicate(self):
        leading_duplicate = {
            "close_reason": "Duplicate: sofa-a covers the same metadata edit",
            "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "duplicate"}}}}
        self.assertEqual(report.outcome(leading_duplicate), "duplicate")

        # Not leading with the word, so only the dedupe decision keeps it out of "other": the decision reads
        # duplicate, so the row reads "duplicate" and not the raw close-reason fragment.
        mid_sentence = {
            "close_reason": "Candidates checked: sofa-a. Duplicate remained.",
            "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "duplicate"}}}}
        self.assertEqual(report.outcome(mid_sentence), "duplicate")

        # A terminal close reason still wins over dedupe metadata, exactly as before the carve-out.
        abandoned = {
            "close_reason": "Abandoned: denied by operator",
            "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "duplicate"}}}}
        self.assertEqual(report.outcome(abandoned), "abandoned")

        # The legacy shape the carve-out exists for: unique decision, dedupe text as the close reason.
        unique_close = {
            "close_reason": "Candidates checked: sofa-a. no duplicate remained.",
            "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "unique"}}}}
        self.assertEqual(report.outcome(unique_close), "other")

        # The duplicate decision branch on its own: the reason names no outcome word, so only the
        # decision can categorize this close as "duplicate". Categorizing by wording would fall
        # through to the raw reason fragment, which is what makes this case the branch's sensor.
        decision_only = {
            "close_reason": "Candidates checked: sofa-a. none remained.",
            "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "duplicate"}}}}
        self.assertEqual(report.outcome(decision_only), "duplicate")
