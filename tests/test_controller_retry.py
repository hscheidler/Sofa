"""The retry counter is read back from a Beads label, so a malformed suffix must not block release."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller
from sofa.ledger import PROJECT_ACTOR


def release(row, *, name="step-a", legacy=False, forced=False, repo=None):
    """Call failed_issue with stubbed bd/activity; return bd argvs and the emitted events."""
    argvs = []
    stream = io.StringIO()

    def fake_bd(_repo, _env, *args):
        argvs.append(args)
        return "[]"

    def fake_activity(event, **fields):
        stream.write(json.dumps(dict(event=event, **fields)) + "\n")

    with patch.object(controller, "bd", fake_bd), patch.object(controller, "activity", fake_activity):
        controller.failed_issue(Path(repo or "/nonexistent"), {}, dict(row), name, "boom",
                                forced=forced, legacy=legacy)
    return argvs, [json.loads(text) for text in stream.getvalue().splitlines()]


class RetryLabelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def malformed(self):
        return {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
                "labels": ["sofa:retry:step-a:junk"]}

    def test_malformed_label_requeues_instead_of_raising(self):
        argvs, _events = release(self.malformed(), repo=self.tmp.name)
        self.assertEqual(len(argvs), 1)
        argv = argvs[0]
        self.assertIn("sofa:retry:step-a:2", argv)
        self.assertNotIn(controller.HOLD, argv)
        self.assertIn("open", argv)

    def test_malformed_label_is_reported_with_the_raw_value(self):
        _argvs, events = release(self.malformed(), repo=self.tmp.name)
        anomalies = [event for event in events if event["event"] == "retry.label.malformed"]
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["label"], "sofa:retry:step-a:junk")
        self.assertEqual(anomalies[0]["step"], "step-a")
        self.assertIn("issue.disposition", [event["event"] for event in events])

    def test_integer_label_still_increments(self):
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:1"]}
        argvs, _events = release(row, repo=self.tmp.name)
        argv = argvs[0]
        self.assertIn("sofa:retry:step-a:2", argv)
        notes = argv[argv.index("--append-notes") + 1]
        self.assertIn("attempt 2/3", notes)

    def test_repeated_failure_holds_at_attempt_three(self):
        # c3-integer-unchanged: the repeated-failure scenario at
        # tests/controller_conformance.py:216-224 reaches attempt 3/3 and the hold
        # label. That file is excluded by the unit command's pattern, so the same
        # expectation is pinned here at unit level: numeric suffix parsed as-is,
        # count 3 of 3, held, notes carry "attempt 3/3".
        row = {"id": "x", "status": "in_progress", "assignee": PROJECT_ACTOR,
               "labels": ["sofa:retry:step-a:2"]}
        argvs, events = release(row, repo=self.tmp.name)
        argv = argvs[0]
        self.assertIn(controller.HOLD, argv)
        self.assertNotIn("sofa:retry:step-a:3", argv)
        self.assertIn("--remove-label", argv)
        self.assertIn("sofa:retry:step-a:2", argv)
        notes = argv[argv.index("--append-notes") + 1]
        self.assertIn("attempt 3/3", notes)
        self.assertEqual([e["attempt"] for e in events if e["event"] == "issue.disposition"], [3])

    def test_ownership_guard_runs_before_parsing(self):
        row = {"id": "x", "status": "open", "assignee": "", "labels": ["sofa:retry:step-a:junk"]}
        argvs = []

        def fake_bd(_repo, _env, *args):
            argvs.append(args)
            return "[]"

        with patch.object(controller, "bd", fake_bd), \
                patch.object(controller, "activity", lambda *a, **k: None):
            with self.assertRaises(ValueError) as caught:
                controller.failed_issue(Path(self.tmp.name), {}, row, "step-a", "boom")
        self.assertIn("cannot release a step not owned by this controller", str(caught.exception))
        self.assertEqual(argvs, [])

    def test_integer_label_helper_returns_parsed_value_without_anomaly(self):
        # c3-integer-unchanged: the helper returns the parsed integer unchanged and
        # logs nothing: no retry.label.malformed anomaly for a well-formed suffix.
        events = []
        with patch.object(controller, "activity",
                          lambda event, **fields: events.append((event, fields))):
            count = controller._retry_attempt("sofa:retry:s:2", "sofa:retry:s:",
                                              issue="i", step="s")
            # "unchanged": the helper returns the parsed integer as-is; the retry
            # increment belongs to failed_issue, not to this helper.
            first = controller._retry_attempt("sofa:retry:s:1", "sofa:retry:s:",
                                              issue="i", step="s")
        self.assertIsInstance(count, int)
        self.assertEqual(count, 2)
        self.assertEqual(first, 1)
        self.assertEqual(events, [])

    def test_planning_projection_never_parses_the_counter(self):
        # c6-scope-boundary: the counter is parsed only in controller._retry_attempt;
        # sofa/planning.py strips retry labels without reading their value.
        source = (Path(controller.__file__).parent / "planning.py").read_text()
        self.assertNotIn("_retry_attempt", source)


class StaticDiagnosticsTest(unittest.TestCase):
    def test_ruff_stays_clean_on_the_changed_module_and_test(self):
        # c5-no-new-diagnostics: no new static diagnostic on the module under change
        # or this test file; the profile's lint check (python -m ruff check .) runs
        # the same rule over the same config from the repo root.
        root = Path(controller.__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "sofa/controller.py",
             "tests/test_controller_retry.py"],
            capture_output=True, text=True, cwd=str(root))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
