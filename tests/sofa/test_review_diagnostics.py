"""Round-count guards for review logging and reporting."""
import unittest

from tests.sofa.test_promote import FakeStore, finding, item, promoter, report


class TestRoundCounts(unittest.TestCase):
    def _findings(self, restatements, addressed):
        rows = []
        for i in range(restatements):
            row = finding("minor")
            row.update(status="open", cause="shared-cause", signature="shared-cause",
                       location="src/sofa/shared.py:%d" % (i + 1),
                       scenario="same finding restated %d" % i)
            rows.append(row)
        for i in range(addressed):
            row = finding("major")
            row.update(status="addressed", cause="addressed-%d" % i,
                       signature="addressed-%d" % i, location="src/sofa/addressed-%d.py" % i)
            rows.append(row)
        return rows

    def _run_review(self, rows, extra=None):
        events = []
        p = promoter(FakeStore())
        p.perspectives = lambda m: (["review-behavior"], 1)
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.git = lambda tree, *args: "HEAD0" if args[:1] == ("rev-parse",) else "SHA0"
        p.log = lambda event, **kw: events.append((event, kw))
        p.comment = lambda number, body: None
        p.finalize = lambda run, out: None
        p.send_to_polish = lambda task, m: "implement"
        p.send_to_rework = lambda task, m, reason: "implement"
        p.project_validate = lambda task, m, nxt, **kw: nxt

        def model_turn(task, step, context, **kw):
            out = report("LGTM", rows)
            out.update(extra or {})
            return out, "run-1"

        p.model_turn = model_turn
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        t["metadata"]["sofa"]["impl"] = {"base": "BASE0"}
        p.review(t, t["metadata"]["sofa"])
        return events, t["metadata"]["sofa"]

    def test_log_records_collapse_and_addressed(self):
        events, _ = self._run_review(self._findings(3, 1))
        event = next(kw for name, kw in events if name == "implement.review")
        self.assertEqual(event.get("collapsed_restatements"), 2)
        self.assertEqual(event.get("already_addressed"), 1)

    def test_collapsed_counts_group_by_cause_ignoring_signatures(self):
        rows = []
        for cause, signature in (("shared-cause", "sig-a"), ("shared-cause", ""),
                                 ("shared-cause", "sig-b")):
            row = finding("minor")
            row.update(status="open", cause=cause, signature=signature,
                       location="src/sofa/shared.py", scenario="same finding restated")
            rows.append(row)
        events, _ = self._run_review(rows)
        event = next(kw for name, kw in events if name == "implement.review")
        self.assertEqual(event.get("collapsed_restatements"), 2)

    def test_stored_round_carries_the_computed_counts(self):
        events, m = self._run_review(self._findings(3, 1))
        event = next(kw for name, kw in events if name == "implement.review")
        review = m["impl"]["adversarial_review"]
        self.assertEqual(review.get("collapsed_restatements"), 2)
        self.assertEqual(review.get("already_addressed"), 1)
        self.assertEqual(review.get("collapsed_restatements"), event.get("collapsed_restatements"))
        self.assertEqual(review.get("already_addressed"), event.get("already_addressed"))

    def test_malformed_prior_findings_degrades_history_to_zero(self):
        events, _ = self._run_review(self._findings(1, 0))
        event = next(kw for name, kw in events if name == "implement.review_context")
        self.assertEqual(event.get("history"), 0)

    def test_report_states_counts(self):
        m = {"impl": {"adversarial_review": {
            "decision": "rework", "reviewers": ["review-behavior"],
            "verdicts": {"review-behavior": "reject"}, "findings": {},
            "collapsed_restatements": 7, "already_addressed": 3}}}
        text = promoter().review_report(m, "rework")
        self.assertRegex(text, r"(?i)collapsed(?:_| )restatements?\D{0,24}7")
        self.assertRegex(text, r"(?i)already[-_ ]addressed\D{0,24}3")

    def test_counts_from_round_data_only(self):
        events, _ = self._run_review(
            self._findings(2, 2),
            {"retrospective": "collapsed_restatements=99 already_addressed=99"})
        event = next(kw for name, kw in events if name == "implement.review")
        self.assertEqual(event.get("collapsed_restatements"), 1)
        self.assertEqual(event.get("already_addressed"), 2)
        self.assertNotEqual(event.get("collapsed_restatements"), 99)
        self.assertNotEqual(event.get("already_addressed"), 99)
