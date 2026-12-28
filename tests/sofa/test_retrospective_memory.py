"""Hourly retrospective scans keep learnings in memory; the weekly review files issues."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project_planner, self_improvement
from sofa.storage import Store


def _retro(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n",
                    encoding="utf-8")


def _memory_entries(repo):
    return {entry["id"]: entry for entry in
            self_improvement.retrospective_learnings(Store(Path(repo)))}


class RetrospectiveScanMemoryTests(unittest.TestCase):
    def test_hourly_scan_aggregates_learnings_and_survives_log_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            logs = repo / ".sofa" / "logs" / "steps"
            _retro(logs / "step-a.retro.jsonl", [
                {"step": "implement", "missing": "No source excerpt", "friction": "Reran full suite",
                 "cheaper": "unsure", "wanted": "none"},
                {"step": "implement", "missing": "No source excerpt", "friction": "none"},
            ])
            _retro(logs / "step-b.retro.jsonl", [
                {"step": "implement", "missing": "No source excerpt", "wanted": "Name rejected option"},
            ])
            first = self_improvement.scan_retrospectives(repo)
            self.assertEqual((first["new_records"], first["learnings"]), (3, 3))
            self.assertEqual((first["created"], first["updated"]), (3, 0))
            entries = _memory_entries(repo)
            missing = next(entry for entry in entries.values() if entry["field"] == "missing")
            self.assertEqual(missing["count"], 3)
            self.assertEqual(missing["text"], "no source excerpt")
            self.assertEqual(missing["step"], "implement")
            # "unsure" is not a learning and placeholders are ignored.
            self.assertNotIn("cheaper", {entry["field"] for entry in entries.values()})
            self.assertEqual(len(entries), 3)

            second = self_improvement.scan_retrospectives(repo)
            self.assertEqual((second["new_records"], second["learnings"], second["updated"]), (0, 0, 0))
            self.assertEqual(_memory_entries(repo)[missing["id"]]["count"], 3)

            # Logs can now be removed; the memories and scan state survive.
            for path in logs.glob("*.retro.jsonl"):
                path.unlink()
            after_cleanup = self_improvement.scan_retrospectives(repo)
            self.assertEqual(after_cleanup["new_records"], 0)
            self.assertEqual(_memory_entries(repo)[missing["id"]]["count"], 3)

            # A new log with the same learning increments the existing memory.
            _retro(logs / "step-c.retro.jsonl", [
                {"step": "implement", "missing": "No source excerpt"},
            ])
            third = self_improvement.scan_retrospectives(repo)
            self.assertEqual((third["new_records"], third["created"], third["updated"]), (1, 0, 1))
            self.assertEqual(_memory_entries(repo)[missing["id"]]["count"], 4)

    def test_cli_scan_runs_against_sofa_project_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _retro(repo / ".sofa" / "logs" / "steps" / "step-x.retro.jsonl",
                   [{"step": "review", "friction": "Repeated rebase"}])
            output = io.StringIO()
            with patch_env(SOFA_PROJECT_ROOT=str(repo)), contextlib.redirect_stdout(output):
                code = self_improvement.main(["--scan"])
            self.assertEqual(code, 0)
            self.assertIn("retrospective scan:", output.getvalue())
            self.assertEqual(next(iter(_memory_entries(repo).values()))["text"], "repeated rebase")

    def test_isolated_script_entrypoint_writes_memory_files(self):
        # The controller launches compute workers with ``python -I self_improvement.py --scan``:
        # relative imports inside the script used to fail with "attempted relative import with no
        # known parent package" and leave no retrospective memory files.
        script = Path(__file__).resolve().parents[2] / "src" / "sofa" / "self_improvement.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _retro(repo / ".sofa" / "logs" / "steps" / "step-script.retro.jsonl",
                   [{"step": "implement", "friction": "Full suite runs too often"}])
            env = {**os.environ, "SOFA_PROJECT_ROOT": str(repo)}
            scan = subprocess.run([sys.executable, "-I", str(script), "--scan"], env=env,
                                  capture_output=True, text=True)
            self.assertEqual(scan.returncode, 0, scan.stderr)
            self.assertIn("retrospective scan:", scan.stdout)
            self.assertTrue(list((repo / ".sofa" / "memory").glob("retrospective-learning--*.md")))
            empty = Path(tmp) / "empty"
            empty.mkdir()
            review = subprocess.run([sys.executable, "-I", str(script), "--review"],
                                    env={**os.environ, "SOFA_PROJECT_ROOT": str(empty)},
                                    capture_output=True, text=True)
            self.assertEqual(review.returncode, 0, review.stderr)
            self.assertIn("retrospective review:", review.stdout)


def patch_env(**values):
    return mock.patch.dict(os.environ, values)


class RetrospectiveReviewTests(unittest.TestCase):
    def _seed(self, repo):
        logs = repo / ".sofa" / "logs" / "steps"
        _retro(logs / "step-1.retro.jsonl", [
            {"step": "implement", "friction": "Full suite runs too often"},
            {"step": "review", "wanted": "Cheaper review model"},
        ])
        _retro(logs / "step-2.retro.jsonl", [
            {"step": "review", "missing": "Stale plan file path"},
        ])
        self_improvement.scan_retrospectives(repo)
        entries = _memory_entries(repo)
        by_text = {entry["text"]: entry for entry in entries.values()}
        return (by_text["full suite runs too often"], by_text["cheaper review model"],
                by_text["stale plan file path"])

    def test_weekly_review_updates_existing_files_new_and_removes_addressed_memories(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            suite, cheaper, stale = self._seed(repo)
            store = Store(repo)
            existing = store.create(
                title="Speed up the full test suite", description="Full suite runs too often",
                issue_type="chore", labels=["sofa:q-internal-enhancements",
                                             "sofa:next-understand-problem", "sofa:step-pending"],
                metadata={"sofa": {"source": {"path": "internal", "revision": "a" * 40,
                                              "entry_sha256": "x"},
                                   "work_class": "enhancement", "next_step": "understand-problem"}})

            def model_call(prompt):
                self.assertIn(suite["id"], prompt)
                self.assertIn(existing["id"], prompt)
                return {
                    "issues": [
                        {"title": "Speed up the full test suite",
                         "description": "Reuse prepared fixtures between runs.",
                         "work_class": "enhancement", "memory_ids": [suite["id"]],
                         "existing_issue": existing["id"],
                         "update": "Observed again across many implementation runs."},
                        {"title": "Make review prompts point at current files",
                         "description": "Stop injecting stale plan file paths into review prompts.",
                         "work_class": "enhancement", "memory_ids": [cheaper["id"]],
                         "existing_issue": None, "update": ""},
                    ],
                    "remove": [stale["id"]],
                    "evidence": "Reviewed three aggregated memories.",
                }

            summary = self_improvement.review_retrospectives(repo, model_call=model_call)
            self.assertEqual(len(summary["issues"]), 2)
            self.assertEqual(summary["removed"], 3)
            updated = store.issue(existing["id"])
            self.assertIn("Observed again across many implementation runs", updated["notes"])
            self.assertIn(suite["text"], updated["notes"])
            self.assertEqual(len([row for row in store.list(status="open")
                                  if row["id"] != existing["id"]
                                  and "sofa:q-internal-enhancements" in row.get("labels", [])]), 1)
            new = next(row for row in store.list(status="open") if row["id"] != existing["id"]
                       and "sofa:q-internal-enhancements" in row.get("labels", []))
            self.assertIn(cheaper["text"], new["description"])
            self.assertIn("sofa:next-understand-problem", new["labels"])
            self.assertEqual(new["metadata"]["sofa"]["origin"]["kind"], "retrospective-review")
            self.assertEqual(new["metadata"]["sofa"]["origin"]["memories"], [cheaper["id"]])
            self.assertEqual(self_improvement.retrospective_learnings(store), [])

    def test_review_keeps_unmentioned_memories_and_no_memories_skips_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            suite, cheaper, stale = self._seed(repo)
            called = []

            def model_call(prompt):
                called.append(prompt)
                return {"issues": [], "remove": [stale["id"]], "evidence": "stale only"}

            summary = self_improvement.review_retrospectives(repo, model_call=model_call)
            self.assertEqual(summary["removed"], 1)
            remaining = {entry["id"] for entry in self_improvement.retrospective_learnings(Store(repo))}
            self.assertEqual(remaining, {suite["id"], cheaper["id"]})
            self.assertEqual(len(called), 1)

            # Review again with no memories left and no model configured: must not call the model.
            self_improvement.remove_retrospective_learnings(Store(repo), remaining)
            summary = self_improvement.review_retrospectives(
                repo, model_call=lambda prompt: self.fail("model called with no memories"))
            self.assertEqual((summary["memories"], summary["removed"]), (0, 0))

    def test_review_refuses_unknown_memory_and_unknown_existing_issue(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            suite, _cheaper, _stale = self._seed(repo)
            with self.assertRaises(self_improvement.SelfImprovementError):
                self_improvement.review_retrospectives(
                    repo, model_call=lambda prompt: {"issues": [], "remove": ["not-a-memory"],
                                                     "evidence": "x"})
            self.assertIsNotNone(_memory_entries(repo)[suite["id"]])
            with self.assertRaises(self_improvement.SelfImprovementError):
                self_improvement.review_retrospectives(
                    repo, model_call=lambda prompt: {
                        "issues": [{"title": "x", "description": "y", "memory_ids": [suite["id"]],
                                    "existing_issue": "sofa-does-not-exist"}],
                        "remove": [], "evidence": "x"})
            self.assertIsNotNone(_memory_entries(repo)[suite["id"]])


class RetrospectiveScheduleTests(unittest.TestCase):
    def test_hourly_and_weekly_schedules_fire_idempotently(self):
        profile = {
            "source": {"path": "internal"},
            "processes": [
                {"name": "self-improvement", "in": [],
                 "graph": "scan-retrospectives -> compare-actual-to-estimate",
                 "out": "internal-enhancements"},
                {"name": "retrospective-review", "in": [], "graph": "review-retrospectives",
                 "out": "closed-successful"},
            ],
            "scheduling": {"retrospectives": [
                {"kind": "interval", "every": "1h", "name": "retrospective-scan",
                 "processes": ["self-improvement"]},
                {"kind": "interval", "every": "7d", "name": "retrospective-review",
                 "processes": ["retrospective-review"]},
            ]},
        }

        class FakeStore:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields
                return fields

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            store = FakeStore()
            with patch_env(XDG_STATE_HOME=str(Path(tmp) / "state")):
                t0 = 1_000_000.0
                first = self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "a" * 40, now=t0)
                self.assertEqual(len(first), 2)
                titles = {store.items[i]["title"] for i in first}
                self.assertEqual(titles, {"Scheduled retrospective scan", "Weekly retrospective review"})
                scan_item = next(store.items[i] for i in first
                                 if store.items[i]["title"] == "Scheduled retrospective scan")
                review_item = next(store.items[i] for i in first
                                   if store.items[i]["title"] == "Weekly retrospective review")
                self.assertEqual(scan_item["labels"], ["sofa:step:self-improvement.scan-retrospectives"])
                self.assertEqual(review_item["labels"],
                                 ["sofa:step:retrospective-review.review-retrospectives"])
                self.assertEqual(self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "b" * 40, now=t0 + 120), [])
                next_hour = self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "c" * 40, now=t0 + 3600)
                self.assertEqual(len(next_hour), 1)
                self.assertEqual(store.items[next_hour[0]]["title"], "Scheduled retrospective scan")
                weekly = self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "d" * 40, now=t0 + 7 * 86400)
                self.assertEqual(len(weekly), 2)

                only_scan = self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "e" * 40, now=t0 + 2 * 3600,
                    processes=["self-improvement"])
                self.assertEqual(len(only_scan), 1)
                self.assertEqual(store.items[only_scan[0]]["title"], "Scheduled retrospective scan")

    def test_pending_scheduled_item_suppresses_redundant_next_fire_and_dedupes(self):
        from sofa.triggers import dedupe_scheduled_items

        profile = {
            "source": {"path": "internal"},
            "processes": [{"name": "self-improvement", "in": [],
                           "graph": "scan-retrospectives -> compare-actual-to-estimate",
                           "out": "internal-enhancements"}],
            "scheduling": {"retrospectives": [
                {"kind": "interval", "every": "1h", "name": "retrospective-scan",
                 "processes": ["self-improvement"]},
            ]},
        }

        class FakeStore:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields
                return fields

            def list(self, **kwargs):
                return list(self.items.values())

            def close(self, item_id, reason):
                self.items[item_id]["status"] = "closed"
                self.items[item_id]["close_reason"] = reason

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            store = FakeStore()
            with patch_env(XDG_STATE_HOME=str(Path(tmp) / "state")):
                t0 = 1_000_000.0
                first = self_improvement.fire_due_retrospective_items(store, repo, profile, "a" * 40, now=t0)
                self.assertEqual(len(first), 1)
                # Next interval sees the still-open item and does not create another.
                self.assertEqual(self_improvement.fire_due_retrospective_items(
                    store, repo, profile, "b" * 40, now=t0 + 3600), [])
                self.assertEqual(len(store.items), 1)
                # A direct duplicate is closed, keeping the pending item.
                duplicate = dict(store.items[first[0]], id="sofa-dup", updated="2026-12-26T00:00:00Z")
                store.items[duplicate["id"]] = duplicate
                closed = dedupe_scheduled_items(store)
                self.assertEqual([row["id"] for row in closed], ["sofa-dup"])
                self.assertNotEqual(store.items[first[0]].get("status"), "closed")

    def test_controller_scheduler_wires_retrospective_items(self):
        from sofa.controller import Controller
        controller = Controller.__new__(Controller)
        controller.repo = Path(".")
        controller.reviews_at = 0
        events = []
        with mock.patch("sofa.project_config.load_workflow",
                        return_value=({}, {"profile": "sofa",
                                           "processes": ["self-improvement", "retrospective-review"]},
                                      None)), \
                mock.patch("sofa.profile.load_profile", return_value=({"x": 1}, {})), \
                mock.patch("subprocess.check_output", return_value="a" * 40 + "\n"), \
                mock.patch("sofa.self_improvement.fire_due_retrospective_items",
                           return_value=["sofa-retro"]) as fire, \
                mock.patch("sofa.controller.activity",
                           side_effect=lambda *a, **k: events.append((a, k))):
            controller.maybe_fire_scheduled_reviews(object())
        fire.assert_called_once()
        self.assertEqual(sorted(fire.call_args.kwargs["processes"]),
                         ["retrospective-review", "self-improvement"])
        self.assertIn("review.scheduled", [a[0] for a, _ in events])

    def test_project_planner_emits_weekly_retrospective_worker(self):
        profile = {
            "project": "sofa",
            "processes": [
                {"name": "self-improvement", "in": [],
                 "graph": "scan-retrospectives", "out": "internal-enhancements"},
                {"name": "retrospective-review", "in": [],
                 "graph": "review-retrospectives", "out": "closed-successful"},
            ],
            "steps": {
                "scan-retrospectives": {"mechanism": "compute"},
                "review-retrospectives": {"mechanism": "model", "skill": "review-retrospectives",
                                          "cost": "s"},
            },
            "scheduling": {},
        }
        template = {"profile": "sofa",
                    "processes": ["self-improvement", "retrospective-review"]}
        bindings = project_planner.Bindings({"timeout": 60}, profile, {}, {}, "stamp", "sofa", "sofa")
        with mock.patch.object(project_planner, "bindings", return_value=bindings), \
                mock.patch.object(project_planner, "project_models", return_value={}):
            emitted = project_planner.steps(None, {"models": {}, "skills": {}}, template)
        self.assertIn("self-improvement.scan-retrospectives", emitted)
        review = emitted["retrospective-review.review-retrospectives"]
        self.assertNotIn("queue", review)
        self.assertNotIn("cursor", review)
        self.assertIsNone(review["next"])
        self.assertTrue(str(review["command"][-2]).endswith("self_improvement.py"))
        self.assertEqual(review["command"][-1], "--review")


if __name__ == "__main__":
    unittest.main()
