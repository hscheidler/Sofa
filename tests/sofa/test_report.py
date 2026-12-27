"""The read-only status report: output classification, failure class and queue-structured rendering."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sofa import report
from sofa.report import failure_class, outcome, render


class ReportTests(unittest.TestCase):
    def test_outcome_classifies_outputs(self):
        self.assertEqual(outcome({"metadata": {"sofa": {"duplicate_of": "x"}}}), "duplicate")
        self.assertEqual(outcome({"close_reason": "Not reproduced: no scenario"}), "not-reproducible")
        self.assertEqual(outcome({"close_reason": "All 2 planned tasks completed (last x)"}), "done")
        self.assertEqual(outcome({"close_reason": "No candidate same work"}), "superseded")

    def test_outcome_reads_the_close_event(self):
        # The close reason has one home: the close event, presented as close_reason (the work-item schema field).
        self.assertEqual(outcome({"close_reason": "Merged pull request #9: x"}), "done")
        self.assertEqual(outcome({"close_reason": "All 1 planned tasks completed"}), "done")

    def test_a_free_text_close_reason_maps_to_a_category(self):
        # A reason that leads with "fixed directly" or "already …" is its own category, so a free-text close does
        # not decorate the OUTPUTS line with a sentence.
        self.assertEqual(outcome({"close_reason": "fixed directly: _completion now compares the window"}), "fixed-directly")
        self.assertEqual(outcome({"close_reason": "already satisfied by the runner"}), "superseded")
        self.assertEqual(outcome({"close_reason": "Item asks X. Source shows execution already at check-build"}), "superseded")

    def test_outcome_never_returns_a_bare_closed(self):
        # A reason that matches no category is shown as itself; a missing reason is surfaced, not hidden.
        self.assertEqual(outcome({"close_reason": "some other note"}), "some other note")
        self.assertEqual(outcome({}), "closed-without-reason")

    def test_other_work_class_and_legacy_dedupe_reason_stay_a_clean_category(self):
        self.assertEqual(outcome({"close_reason": "Other work class: metadata edit, not code"}), "other")
        legacy = {"close_reason": "Candidates checked: sofa-a. no duplicate remained.",
                  "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "unique"}}}}
        self.assertEqual(outcome(legacy), "other")
        denied = {"close_reason": "Abandoned: denied by operator",
                  "metadata": {"sofa": {"work_class": "other", "dedupe": {"decision": "unique"}}}}
        self.assertEqual(outcome(denied), "abandoned")

    def test_failure_class_separates_transient_from_fatal(self):
        self.assertEqual(failure_class("HTTPError: HTTP Error 429: Too Many Requests"), "transient")
        self.assertEqual(failure_class(
            "NotDispatched: gateway rate-limited the request (HTTP 429); no inference"), "transient")
        self.assertEqual(failure_class("Refused: claim or source changed"), "fatal")
        self.assertEqual(failure_class("KeyError: 'operations'"), "fatal")

    def test_a_provider_or_model_answer_that_did_not_arrive_is_retry_waste(self):
        # retrying is the right response, so these are transient, not "needs attention"
        for error in ("Refused: provider did not return plain assistant text",
                      "Refused: provider did not finish the answer (truncated or filtered)",
                      "ValueError: incomplete handover: expected an object",
                      "Refused: unknown protection verdict",
                      "Refused: unknown test integrity",
                      "ValueError: missing text: rollback",
                      "Refused: edit would overwrite an existing file: tests/test_runner.py",
                      "HTTPError: HTTP Error 502: Bad Gateway",
                      "Refused: empty response from https://codeberg.org/api/v1/repos/x/pulls/9 (HTTP 200)",
                      "Refused: Your last reply was not one JSON object. Return the final result again as a single JSON object with exactly these keys and types: verdict: ?.",
                      "ValueError: adversarial-review: assistant reply is not a single JSON object (Expecting value, line 1, column 1)",
                      'Refused: non-JSON response from https://codeberg.org/api/v1/repos/x/pulls/9 (HTTP 502): "<html>"'):
            with self.subTest(error=error):
                self.assertEqual(failure_class(error), "transient")

    def test_failed_run_with_progress_is_not_waste(self):
        # A failed run that already made progress was resumed and failed later; it is not waste.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE runs (state TEXT, progress INTEGER)")
                db.executemany("INSERT INTO runs (state, progress) VALUES (?, ?)",
                               [("failed", 1), ("failed", 0), ("done", 1)])
                db.execute("CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost INTEGER)")
            ledger = report._ledger(path)
        self.assertEqual(ledger["runs"]["failed"], 1)
        self.assertEqual(ledger["runs"]["done"], 1)

    def test_a_failed_run_stopped_at_progress_zero_is_counted_as_waste(self):
        # Inverted-filter guard: a failed run with progress 0 must still be counted.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE runs (state TEXT, progress INTEGER)")
                db.executemany("INSERT INTO runs (state, progress) VALUES (?, ?)",
                               [("failed", 0), ("done", 1)])
                db.execute("CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost INTEGER)")
            ledger = report._ledger(path)
        self.assertEqual(ledger["runs"]["failed"], 1)
        self.assertEqual(ledger["runs"]["done"], 1)

    def test_a_failed_run_with_null_progress_counts_as_waste(self):
        # A failed run that booked no progress mark (NULL) stopped before any step advanced, so it is
        # waste: the COALESCE NULL arm must stay, or a bare `progress = 0` silently drops it and no
        # other case goes red.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE runs (state TEXT, progress INTEGER)")
                db.executemany("INSERT INTO runs (state, progress) VALUES (?, ?)",
                               [("failed", None), ("done", 1)])
                db.execute("CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost INTEGER)")
            ledger = report._ledger(path)
        self.assertEqual(ledger["runs"]["failed"], 1)
        self.assertEqual(ledger["runs"]["done"], 1)

    def test_a_parked_item_without_the_label_is_still_counted(self):
        issues = [{"id": "sofa-x", "status": "open", "labels": [], "metadata": {"sofa": {
            "next_step": "parked", "park_reason": "Correction limit 2 reached"}}}]

        class Store:
            def list(self, **kw):
                return issues

            def ready(self, **kw):
                return []
        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")
        self.assertEqual(data["internal"]["failed_work"], 1)
        self.assertEqual([p["id"] for p in data["parked"]], ["sofa-x"])

    def test_a_closed_item_with_stale_parked_metadata_is_not_waiting_or_failed_work(self):
        # A task closed directly (superseded / not reproducible) can still carry next_step=parked. Closed work must
        # not appear in INTERNAL QUEUES or FAILED WORK.
        issues = [{"id": "sofa-closed", "status": "closed",
                   "labels": ["sofa:q-ready-for-implementation", "sofa:waiting"],
                   "metadata": {"sofa": {"next_step": "parked", "park_reason": "old",
                                         "source": {"path": "internal"}}}},
                  {"id": "sofa-open", "status": "open", "labels": ["sofa:q-ready-for-implementation"],
                   "metadata": {"sofa": {"next_step": "implement"}}}]

        class Store:
            def list(self, **kw):
                return issues

            def ready(self, **kw):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")
        self.assertEqual(data["internal"]["failed_work"], 0)
        self.assertEqual(data["parked"], [])
        self.assertEqual(data["internal"]["ready_for_implementation"], 1)
        self.assertEqual(data["internal"]["human_gate"], 0)

    def test_human_gate_counts_only_live_questions(self):
        # The human-gate figure counts live questions, not sofa:waiting labels: a closed waiter whose
        # decision still reads "waiting" carries a stale label, an open waiter is the live question.
        def build_over(issues):
            class Store:
                def list(self, **kw):
                    return issues

                def ready(self, **kw):
                    return []

            with tempfile.TemporaryDirectory() as tmp:
                return report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")

        stale = {"id": "sofa-stale", "status": "closed", "labels": ["sofa:waiting"],
                 "metadata": {"sofa": {"decision": {"state": "waiting"}}}}
        live = {"id": "sofa-live", "status": "open", "labels": ["sofa:waiting"],
                "metadata": {"sofa": {"decision": {"state": "waiting"}}}}
        # A label left behind after the decision stopped waiting is not counted either: counting labels alone
        # would report a question nobody can answer, so the decision state decides on an open item too. This is
        # the case that separates the fix from the label-only count (open + sofa:waiting + decision approved).
        answered = {"id": "sofa-answered", "status": "open", "labels": ["sofa:waiting"],
                    "metadata": {"sofa": {"decision": {"state": "approved"}}}}
        self.assertEqual(build_over([stale, live])["internal"]["human_gate"], 1)
        self.assertEqual(build_over([stale])["internal"]["human_gate"], 0)
        self.assertEqual(build_over([answered])["internal"]["human_gate"], 0)
        self.assertEqual(build_over([stale, live, answered])["internal"]["human_gate"], 1)

    def test_abandoned_is_a_clean_outcome_category(self):
        self.assertEqual(outcome({"close_reason": "Abandoned: stale failed-work (parked: correction limit)"}),
                         "abandoned")

    def test_render_shows_parked_items_and_blocked_ready_work(self):
        data = dict(
            project="sofa", date="12/9/2026",
            issues=9, incoming=5, backlog=4, completed=1, tasks=4, input_queues={"enhancement": 3},
            internal=dict(ready_for_implementation=44, claimable=0, blocked=44, human_gate=1, reproduce=0,
                          in_progress=1, failed_work=19),
            parked=[{"id": "sofa-6d9a17aa2f05cb9a5b18517d6e3b745b", "title": "Add X",
                     "reason": "Correction limit 2 reached: check-build failed"}],
            outputs={"duplicate": 1}, failed=dict(transient=0, fatal=0, fatal_causes=[]), ledger={})
        text = render(data)
        self.assertIn("failed-work 19 (parked for operator review)", text)
        self.assertIn("44 labeled (0 claimable, 44 blocked)", text)
        self.assertIn("FAILED WORK (parked; their dependents wait)", text)
        self.assertIn("sofa-6d9a17aa2f05cb9a5b18517d6e3b745b", text)   # a copyable, full id
        self.assertNotIn("sofa-6d9a17aa2f05cb9a5b1 ", text)
        self.assertIn("Correction limit 2 reached", text)

    def test_render_structures_queues_and_cost(self):
        # Gate run sofa-1c9342d: this cost-table sensor stays as written; the
        # foreign-ledger fix reads cost behind report.build, not here.
        data = dict(
            project="sofa", date="12/7/2026",
            issues=9, incoming=5, backlog=4, completed=1, tasks=4, input_queues={"enhancement": 3},
            internal=dict(ready_for_implementation=2, human_gate=1, reproduce=1, in_progress=0),
            outputs={"duplicate": 1},
            failed=dict(transient=7, fatal=3, fatal_causes=[{"cause": "claim or source changed", "count": 3}]),
            ledger=dict(runs={"done": 8, "failed": 10}, requests=11, spent_pico_usd=2_000_000_000_000,
                        cost=[dict(provider="strata", model="deepseek/x", requests=11, tokens=1000,
                                   pico_usd=2_000_000_000_000)]))
        text = render(data)
        self.assertIn("SOFA REPORT for sofa, 12/7/2026", text)
        self.assertIn("incoming 5   backlog 4   completed 1   generated tasks 4", text)
        self.assertIn("transient (retry waste) 7   fatal (needs attention) 3", text)
        self.assertIn("since this launch", text)   # the failure list is scoped to the current run
        self.assertIn("3× claim or source changed", text)
        self.assertIn("Provider", text)
        self.assertIn("strata", text)
        self.assertIn("Total", text)          # the total is a row in the table, not a separate line
        self.assertIn("$2.0000", text)


class WasteAccountingTests(unittest.TestCase):
    def test_a_ledger_without_a_progress_column_still_reads(self):
        # Older ledgers have no progress column; the unfiltered count must still read.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE runs (state TEXT)")
                db.executemany("INSERT INTO runs (state) VALUES (?)", [("failed",), ("done",)])
                db.execute("CREATE TABLE requests (route TEXT, input INTEGER, output INTEGER, cost INTEGER)")
            ledger = report._ledger(path)
        self.assertEqual(ledger["runs"]["failed"], 1)
        self.assertEqual(ledger["runs"]["done"], 1)

    def test_a_ledger_without_a_runs_table_returns_no_figures(self):
        # A foreign or table-less ledger keeps build()'s empty answer instead of raising
        # `no such table: runs`. The connection is mode=ro, so a slipped CREATE or INSERT inside the
        # reader raises OperationalError here rather than quietly writing to the ledger.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE unrelated (x TEXT)")
            self.assertEqual(report._ledger(path), {})

def step_error(error):
    return json.dumps({"time": "2026-12-09T00:00:00+00:00", "event": "step.error", "error": error},
                      separators=(",", ":"))


class FailureWindowTests(unittest.TestCase):
    def log(self, directory, name, errors):
        (Path(directory) / name).write_text("\n".join(step_error(e) for e in errors) + "\n", encoding="utf-8")

    def test_failures_are_counted_from_the_active_log_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.log(tmp, "controller.log", ["Refused: no pull request to merge"])
            self.log(tmp, "controller.log.2026-12-08.26", ["Refused: lost implementation claim"] * 5)
            (Path(tmp) / "last-logs.json").write_text(json.dumps({"log": str(Path(tmp) / "controller.log")}),
                                                      encoding="utf-8")
            counts = report._failures(tmp)
            self.assertEqual(sum(counts.values()), 1)          # the rotated log's history is not re-counted
            self.assertEqual(counts[("fatal", "Refused: no pull request to merge")], 1)

    def test_failures_fall_back_to_the_base_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.log(tmp, "controller.log", ["HTTPError: HTTP Error 429: Too Many Requests"])
            counts = report._failures(tmp)
            self.assertEqual(counts[("transient", "HTTPError: HTTP Error N: Too Many Requests")], 1)

    def test_no_log_reports_no_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sum(report._failures(tmp).values()), 0)


class GateMetadataReportTests(unittest.TestCase):
    @staticmethod
    def waiting(iid, **decision):
        return {"id": iid, "status": "open", "labels": ["sofa:waiting"],
                "metadata": {"sofa": {"decision": dict(state="waiting", **decision)}}}

    def build_over(self, issues):
        class Store:
            def list(self, **kw):
                return issues

            def ready(self, **kw):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            return report.build(Store(), Path(tmp) / "ledger.db", tmp, "sofa")

    def test_source_inspection_count(self):
        issues = [self.waiting("a", question_kind="source-inspection"),
                  self.waiting("b", question_kind="source-inspection"),
                  self.waiting("c", question_kind="scope")]
        data = self.build_over(issues)
        self.assertEqual(data["internal"].get("human_gates_by_kind"),
                         {"source-inspection": 2, "scope": 1})
        self.assertIn("source-inspection=2", render(data))

    def test_per_step_counts(self):
        issues = [self.waiting("a", step="separate-defects"),
                  self.waiting("b", step="separate-defects"),
                  self.waiting("c", step="adversarial-review")]
        data = self.build_over(issues)
        self.assertEqual(data["internal"].get("human_gates_by_step"),
                         {"separate-defects": 2, "adversarial-review": 1})
        text = render(data)
        self.assertIn("separate-defects=2", text)
        self.assertIn("adversarial-review=1", text)

    def test_per_cause_counts_and_total(self):
        issues = [self.waiting("a", question_kind="source-inspection"),
                  self.waiting("b", question_kind="other")]
        data = self.build_over(issues)
        by_cause = data["internal"].get("human_gates_by_kind")
        self.assertEqual(by_cause, {"source-inspection": 1, "other": 1})
        self.assertEqual(sum(by_cause.values()), data["internal"]["human_gate"])
        self.assertEqual(data["internal"]["human_gate"], len(issues))
        text = render(data)
        self.assertIn("source-inspection=1", text)
        self.assertIn("other=1", text)


if __name__ == "__main__":
    unittest.main()
