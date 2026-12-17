"""The retry counter is read back from a label, so a malformed suffix must not block release."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller
from diwan import PROJECT_ACTOR


def release(row, *, name="step-a", legacy=False, forced=False, repo=None):
    """Call failed_issue with a stubbed store/activity; return the typed calls and the events."""
    calls = []
    stream = io.StringIO()

    class FakeStore:
        def __init__(self, _repo):
            pass

        def update(self, item, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
            calls.append({"item": item, "add": sorted(add), "remove": sorted(remove), "set": set or {}})
            return dict(row)

    def fake_activity(event, **fields):
        stream.write(json.dumps(dict(event=event, **fields)) + "\n")

    with patch.object(controller, "_store", lambda r: FakeStore(r)), \
            patch.object(controller, "activity", fake_activity):
        controller.failed_issue(Path(repo or "/nonexistent"), {}, dict(row), name, "boom",
                                forced=forced, legacy=legacy)
    return calls, [json.loads(text) for text in stream.getvalue().splitlines()]


class RetryLabelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def malformed(self):
        return {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
                "labels": ["sofa:retry:step-a:junk"]}

    def test_malformed_label_requeues_instead_of_raising(self):
        calls, _events = release(self.malformed(), repo=self.tmp.name)
        self.assertEqual(len(calls), 1)
        self.assertIn("sofa:retry:step-a:2", calls[0]["add"])
        self.assertNotIn(controller.HOLD, calls[0]["add"])
        self.assertEqual(calls[0]["set"]["status"], "open")

    def test_malformed_label_is_reported_with_the_raw_value(self):
        _calls, events = release(self.malformed(), repo=self.tmp.name)
        anomalies = [event for event in events if event["event"] == "retry.label.malformed"]
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["label"], "sofa:retry:step-a:junk")
        self.assertEqual(anomalies[0]["step"], "step-a")
        self.assertIn("issue.disposition", [event["event"] for event in events])

    def test_integer_label_still_increments(self):
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:1"]}
        calls, _events = release(row, repo=self.tmp.name)
        self.assertIn("sofa:retry:step-a:2", calls[0]["add"])
        self.assertIn("attempt 2/3", calls[0]["set"]["notes"])

    def test_repeated_failure_holds_at_attempt_three(self):
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:2"]}
        calls, events = release(row, repo=self.tmp.name)
        self.assertIn(controller.HOLD, calls[0]["add"])
        self.assertNotIn("sofa:retry:step-a:3", calls[0]["add"])
        self.assertIn("sofa:retry:step-a:2", calls[0]["remove"])
        self.assertIn("attempt 3/3", calls[0]["set"]["notes"])
        self.assertEqual([e["attempt"] for e in events if e["event"] == "issue.disposition"], [3])

    def test_ownership_guard_runs_before_parsing(self):
        row = {"id": "x", "status": "open", "assignee": "", "labels": ["sofa:retry:step-a:junk"]}
        calls = []

        class FakeStore:
            def __init__(self, _repo):
                pass

            def update(self, *a, **k):
                calls.append(1)

        with patch.object(controller, "_store", lambda r: FakeStore(r)), \
                patch.object(controller, "activity", lambda *a, **k: None):
            with self.assertRaises(ValueError) as caught:
                controller.failed_issue(Path(self.tmp.name), {}, row, "step-a", "boom")
        self.assertIn("cannot release a step not owned by this controller", str(caught.exception))
        self.assertEqual(calls, [])

    def test_integer_label_helper_returns_parsed_value_without_anomaly(self):
        events = []
        with patch.object(controller, "activity",
                          lambda event, **fields: events.append((event, fields))):
            count = controller._retry_attempt("sofa:retry:s:2", "sofa:retry:s:", issue="i", step="s")
            first = controller._retry_attempt("sofa:retry:s:1", "sofa:retry:s:", issue="i", step="s")
        self.assertIsInstance(count, int)
        self.assertEqual(count, 2)
        self.assertEqual(first, 1)
        self.assertEqual(events, [])

    def test_planning_projection_never_parses_the_counter(self):
        source = (Path(controller.__file__).parent / "planning.py").read_text()
        self.assertNotIn("_retry_attempt", source)


class StaticDiagnosticsTest(unittest.TestCase):
    def test_ruff_stays_clean_on_the_changed_module_and_test(self):
        root = Path(controller.__file__).resolve().parents[2]
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "src/sofa/controller.py",
             "tests/sofa/test_controller_retry.py"],
            capture_output=True, text=True, cwd=str(root))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class DispositionVisibilityTest(unittest.TestCase):
    """Requirement 467: the operator can see why the run failed and what limited it.

    The operator-visible facts given to failed_issue must surface on the
    issue.disposition event and in the held-for-inspection note; a disposition
    that drops them hides the limiting resource from the operator.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def release_with(self, row, **fields):
        calls, stream = [], io.StringIO()

        class FakeStore:
            def __init__(self, _repo):
                pass

            def update(self, item, *, add=(), remove=(), guard=None, set=None,
                       metadata=None, priority=None):
                calls.append({"item": item, "add": sorted(add), "remove": sorted(remove),
                              "set": set or {}})
                return dict(row)

        def fake_activity(event, **event_fields):
            stream.write(json.dumps(dict(event=event, **event_fields)) + "\n")

        forced = fields.pop("forced", False)
        legacy = fields.pop("legacy", False)
        with patch.object(controller, "_store", lambda r: FakeStore(r)), \
                patch.object(controller, "activity", fake_activity):
            controller.failed_issue(Path(self.tmp.name), {}, dict(row), "step-a", "boom",
                                    forced=forced, legacy=legacy, **fields)
        return calls, [json.loads(text) for text in stream.getvalue().splitlines()]

    def test_disposition_event_and_park_note_expose_the_operator_visible_fields(self):
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:2"]}
        calls, events = self.release_with(
            row, cause="provider timeout", progress="2026-07-14T10:04:05Z",
            limiting_resource="classifier slot", delay=120, model="strata",
            budget_boost=1.5, pause_reason="awaiting inspection")
        event, = [e for e in events if e["event"] == "issue.disposition"]
        self.assertEqual(event["cause"], "provider timeout")
        self.assertEqual(event["progress"], "2026-07-14T10:04:05Z")
        self.assertEqual(event["delay"], 120)
        self.assertEqual(event["model"], "strata")
        self.assertEqual(event["budget_boost"], 1.5)
        note = calls[0]["set"]["notes"]
        for clause in ("provider timeout", "2026-07-14T10:04:05Z", "classifier slot",
                       "awaiting inspection"):
            self.assertIn(clause, note)

    def test_event_keeps_its_old_shape_when_no_facts_are_given(self):
        # The exclusion side: a caller with none of the new facts must emit exactly the pre-change
        # event, or every downstream reader re-interprets an absent fact as a null one.
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:2"]}
        _calls, events = self.release_with(row)
        event, = [e for e in events if e["event"] == "issue.disposition"]
        absent = ("cause", "progress", "limiting_resource", "delay", "model", "budget_boost",
                  "pause_reason")
        for key in absent:
            self.assertNotIn(key, event)

    def test_held_note_names_the_facts_on_the_park_branch(self):
        # Requirement 467 on the park path: the held-for-inspection note is what an operator opens to
        # learn why the item stopped, so the clauses must survive the forced/held branch too.
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:2"]}
        calls, events = self.release_with(
            row, forced=True, cause="provider timeout", progress="2026-07-14T10:04:05Z",
            limiting_resource="classifier slot", pause_reason="awaiting inspection")
        self.assertIn(controller.HOLD, calls[0]["add"])
        note = calls[0]["set"]["notes"]
        self.assertIn("held for inspection", note)
        for clause in ("cause: provider timeout", "last progress: 2026-07-14T10:04:05Z",
                       "limited by: classifier slot", "pause: awaiting inspection"):
            self.assertIn(clause, note)
        event, = [e for e in events if e["event"] == "issue.disposition"]
        self.assertEqual(event["outcome"], "held for inspection")


if __name__ == "__main__":
    unittest.main()
