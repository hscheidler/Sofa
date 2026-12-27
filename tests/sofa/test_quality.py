"""Quality heatmap component: component discovery, smell scoring, report and monthly trigger."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project_planner, quality
from sofa.project_config import resolve_workflow


def _git(repo, *args):
    subprocess.check_call(["git", "-C", str(repo), *args],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_repo(tmp):
    repo = Path(tmp) / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "quality@example.com")
    _git(repo, "config", "user.name", "Quality Test")
    (repo / "src" / "alpha").mkdir(parents=True)
    (repo / "src" / "beta").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "src" / "alpha" / "a.py").write_text(
        "def a():\n    value = 1\n    return value\n" * 4, encoding="utf-8")
    (repo / "src" / "beta" / "b.py").write_text(
        "def b():\n    return 2\n" * 4, encoding="utf-8")
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    (repo / "tests" / "test_beta.py").write_text("def test_beta():\n    assert True\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


def group_reply(prompt):
    return {
        "components": [
            {"id": "alpha", "name": "Alpha", "kind": "module-group",
             "paths": ["src/alpha/**"], "test_paths": ["tests/test_a.py"]},
            {"id": "beta", "name": "Beta", "kind": "module-group",
             "paths": ["src/beta/**"], "test_paths": ["tests/test_beta.py"]},
        ]
    }


def smell_model(alpha_observations=1, beta_observations=0, *, fail_scope=None):
    def call(prompt):
        if "grouping the files" in prompt:
            return group_reply(prompt)
        family = prompt.split("Smell family: ", 1)[1].split("\n", 1)[0]
        scope = prompt.split("Scope: ", 1)[1].split("\n", 1)[0]
        if fail_scope and fail_scope in scope:
            raise RuntimeError("model unavailable")
        observations = []
        if family == "implementation":
            count = alpha_observations if "alpha" in scope else beta_observations
            for index in range(count):
                path = "src/alpha/a.py" if "alpha" in scope else "src/beta/b.py"
                observations.append({
                    "family": family, "category": "long-function",
                    "location": f"{path}:1", "evidence": f"long function {index}",
                    "occurrence_unit": "function", "confidence": "high", "method": "inspection",
                })
        return {"observations": observations, "inspected_files": [], "unexamined_files": [],
                "unexamined_categories": [], "notes": ""}
    return call


class ComponentDiscoveryTests(unittest.TestCase):
    def test_structural_map_assigns_source_and_mirrored_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            mapping = quality.discover_components(repo)
            by_id = {c["id"]: c for c in mapping["components"]}
            self.assertEqual(set(by_id), {"alpha", "beta"})
            self.assertEqual(by_id["alpha"]["origin"], "structural")
            owners = quality._owner_map(quality.list_repo_files(repo), mapping["components"])
            self.assertEqual(owners["src/alpha/a.py"], "alpha")
            self.assertEqual(owners["tests/test_a.py"], "alpha")
            self.assertEqual(owners["tests/test_beta.py"], "beta")
            self.assertTrue((repo / ".sofa" / "quality" / "components.json").is_file())

    def test_model_grouping_is_validated_and_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            calls = []

            def model(prompt):
                calls.append(prompt)
                return group_reply(prompt)

            mapping = quality.discover_components(repo, model_call=model)
            self.assertEqual(mapping["origin"], "model")
            self.assertEqual(len(calls), 1)
            self.assertEqual({c["id"] for c in mapping["components"]}, {"alpha", "beta"})
            # A second discovery reuses the persisted map without calling the model again.
            again = quality.discover_components(repo, model_call=model)
            self.assertEqual(len(calls), 1)
            self.assertEqual({c["id"] for c in again["components"]}, {"alpha", "beta"})

    def test_invalid_model_grouping_falls_back_to_structural(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            mapping = quality.discover_components(
                repo, model_call=lambda prompt: {"components": [
                    {"id": "broken", "paths": ["src/alpha/**"]}]})
            self.assertEqual(mapping["origin"], "structural")
            self.assertTrue(any("model component grouping failed" in w for w in mapping["warnings"]))


class RevisionFormatTests(unittest.TestCase):
    def test_revision_of_accepts_a_sha256_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "sha256"
            repo.mkdir()
            _git(repo, "init", "-q", "--object-format=sha256")
            _git(repo, "config", "user.email", "quality@example.com")
            _git(repo, "config", "user.name", "Quality Test")
            (repo / "file.txt").write_text("fixture\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-q", "-m", "fixture")
            revision = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                               text=True).strip()
            self.assertEqual(len(revision), 64)
            self.assertEqual(quality.revision_of(repo), revision)


class QualityScanTests(unittest.TestCase):
    def test_scan_scores_components_relative_to_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            snapshot = quality.scan_project(repo, now=1_700_000_000,
                                            model_call=smell_model(alpha_observations=2,
                                                                   beta_observations=0))
            by_id = {c["id"]: c for c in snapshot["components"]}
            self.assertEqual(by_id["alpha"]["status"], "scored")
            self.assertEqual(by_id["beta"]["status"], "scored")
            alpha_density = by_id["alpha"]["families"]["implementation"]["raw_density"]
            beta_density = by_id["beta"]["families"]["implementation"]["raw_density"]
            self.assertGreater(alpha_density, beta_density)
            self.assertLess(by_id["alpha"]["score"], by_id["beta"]["score"])
            self.assertEqual(by_id["alpha"]["rank"], 2)
            self.assertEqual(by_id["beta"]["rank"], 1)
            self.assertEqual(by_id["beta"]["score"], 100.0)
            self.assertFalse((repo / ".sofa" / "issues").exists())
            stats = quality.statistics_for_review(repo)
            self.assertEqual([a["area"] for a in stats["areas"]], ["beta", "alpha"])
            report = quality.latest_report(repo)
            self.assertIn("Current quality heatmap", report)
            self.assertIn("baseline heatmap", report)
            html_report = (repo / ".sofa" / "quality" / "report.html").read_text(encoding="utf-8")
            self.assertIn("Code quality heatmap", html_report)
            self.assertIn("Baseline heatmap", html_report)

    def test_scan_project_reports_progress_messages(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            messages = []
            quality.scan_project(repo, now=1_700_000_000,
                                 model_call=smell_model(alpha_observations=1),
                                 progress=messages.append)
            self.assertTrue(any("found 2 components" in message for message in messages))
            self.assertTrue(any("scanning for smell architecture" in message for message in messages))
            self.assertTrue(any("scanning for smell implementation" in message
                                and "component alpha" in message for message in messages))
            self.assertTrue(any("smell implementation" in message and "finished" in message
                                for message in messages))
            self.assertTrue(messages[-1].startswith("quality scan complete:"))

    def test_scan_writes_an_active_scan_status_for_status_reporting(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            seen = []

            def model(prompt):
                seen.append(quality.active_scan_status(repo))
                return smell_model(alpha_observations=1)(prompt)

            quality.scan_project(repo, now=1_700_000_000, model_call=model)
            self.assertTrue(seen)
            active = seen[0]
            self.assertIsNotNone(active)
            self.assertEqual(active["pid"], os.getpid())
            self.assertEqual(active["revision"], quality.revision_of(repo))
            self.assertTrue(active["message"])
            self.assertIsNone(quality.active_scan_status(repo))

    def test_active_scan_status_ignores_dead_process_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            path = repo / ".sofa" / "quality" / "scan-status.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"pid": 99999999, "message": "stale"}))
            self.assertIsNone(quality.active_scan_status(repo))
            path.write_text(json.dumps({"pid": os.getpid(), "message": "scanning"}))
            self.assertEqual(quality.active_scan_status(repo)["message"], "scanning")

    def test_slice_failure_marks_component_provisional_not_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            messages = []
            snapshot = quality.scan_project(
                repo, now=1_700_000_000,
                model_call=smell_model(fail_scope="component beta"), progress=messages.append)
            by_id = {c["id"]: c for c in snapshot["components"]}
            self.assertEqual(by_id["alpha"]["status"], "scored")
            self.assertEqual(by_id["beta"]["status"], "provisional")
            self.assertTrue(snapshot["scan"]["errors"])
            self.assertIsNone(by_id["beta"]["families"]["implementation"]["raw_density"])
            self.assertTrue(any("smell implementation in component beta failed" in message
                                for message in messages))

    def test_changes_and_trends_appear_after_three_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            first = quality.scan_project(repo, now=1_700_000_000,
                                         model_call=smell_model(alpha_observations=3))
            self.assertIn("baseline heatmap", quality.latest_report(repo))
            second = quality.scan_project(repo, now=1_700_100_000,
                                          model_call=smell_model(alpha_observations=1))
            self.assertNotIn("baseline heatmap", quality.latest_report(repo))
            self.assertIn("Changes since the previous scan", quality.latest_report(repo))
            third = quality.scan_project(repo, now=1_700_200_000,
                                         model_call=smell_model(alpha_observations=1))
            report = quality.latest_report(repo)
            self.assertIn("## Trends", report)
            self.assertNotIn("Not enough comparable snapshots", report)
            alpha_first = next(c for c in first["components"] if c["id"] == "alpha")
            alpha_second = next(c for c in second["components"] if c["id"] == "alpha")
            alpha_third = next(c for c in third["components"] if c["id"] == "alpha")
            self.assertGreater(alpha_first["families"]["implementation"]["raw_density"],
                               alpha_second["families"]["implementation"]["raw_density"])
            self.assertAlmostEqual(alpha_second["score"], alpha_third["score"], places=2)


class ReviewStore:
    def __init__(self):
        self.items = []
        self.created = []
        self.counter = 0

    def list(self, *, labels=(), label_any=(), exclude=(), status=None, type=None, assignee=None):
        out = []
        for row in self.items:
            if status is not None and row.get("status") != status:
                continue
            if labels and not set(labels) <= set(row.get("labels") or []):
                continue
            out.append(row)
        return out

    def issue(self, item_id):
        for row in self.items:
            if row["id"] == item_id:
                return row
        raise KeyError(item_id)

    def create(self, **fields):
        self.counter += 1
        item_id = fields.pop("id", f"sofa-q{self.counter}")
        item = {"id": item_id, "status": "open", "notes": "", **fields}
        self.items.append(item)
        self.created.append(fields)
        return item

    def update(self, item_id, *, set=None, metadata=None, add=(), remove=(), guard=None, priority=None):
        row = self.issue(item_id)
        if set:
            row.update(set)
        if metadata is not None:
            row["metadata"] = metadata
        return row


def review_model(*, issue=None, project_issue=None):
    def call(prompt):
        if "grouping the files" in prompt:
            return group_reply(prompt)
        if "Smell family: " in prompt:
            return smell_model()(prompt)
        item = issue
        if "Scope: whole project" in prompt:
            item = project_issue
        if item is None:
            return {"issues": [], "notes": ""}
        return {"issues": [dict(item)], "notes": ""}
    return call


def sample_review_issue(**overrides):
    issue = {
        "title": "Split oversized component into cohesive units",
        "description": "The component mixes several responsibilities and changes ripple across files.",
        "location": "src/alpha/a.py:symbol",
        "evidence": "a.py duplicates dispatch and validation in three functions",
        "observed": "three functions repeat validation and dispatch",
        "expected": "validation and dispatch live in one cohesive module",
        "sensor": "python -m unittest tests.sofa.test_quality",
        "impact": "high",
        "effort": "m",
        "confidence": "high",
        "finding_key": "dup-dispatch",
        "affected_paths": ["src/alpha/a.py"],
        "suggested_change": "extract the shared module validation path",
    }
    issue.update(overrides)
    return issue


class ReviewHookupTests(unittest.TestCase):
    def test_project_and_area_perspectives_partition_all_review_skills(self):
        from sofa.profile import load_profile
        profile, _ = load_profile(name="sofa")
        self.assertEqual(set(quality.PROJECT_REVIEW_PERSPECTIVES) | set(quality.AREA_REVIEW_PERSPECTIVES),
                         set(profile["review_skills"]))
        self.assertFalse(set(quality.PROJECT_REVIEW_PERSPECTIVES) & set(quality.AREA_REVIEW_PERSPECTIVES))
        self.assertEqual(set(quality.AREA_REVIEW_LEVELS.values()),
                         {"component", "class", "function", "file"})

    def test_project_review_files_fast_track_refactoring_issues_and_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality.scan_project(repo, now=1_700_000_000, model_call=review_model())
            store = ReviewStore()
            summary = quality.run_project_review(
                repo, now=1_700_000_100, model_call=review_model(
                    project_issue=sample_review_issue(location="src/alpha/a.py:dispatch")), store=store)
            self.assertEqual(len(store.items), 1)
            self.assertEqual(len(summary["filed"]), 1)
            issue = store.items[0]
            self.assertEqual(issue["labels"], ["sofa:q-internal-issues"])
            self.assertIn("refactoring", issue["description"])
            sofa = issue["metadata"]["sofa"]
            self.assertEqual(sofa["work_class"], "refactoring")
            self.assertEqual(sofa["origin"]["kind"], "quality-review")
            self.assertEqual(sofa["intake_evidence"]["location"], "src/alpha/a.py:dispatch")
            self.assertEqual(sofa["intake_evidence"]["command"],
                             "python -m unittest tests.sofa.test_quality")
            self.assertIn("revision", sofa["intake_evidence"])
            self.assertIn("dup-dispatch", issue["description"])
            # A second scan finding the same location reuses the open issue and adds occurrence evidence.
            again = quality.run_project_review(
                repo, now=1_700_000_200, model_call=review_model(
                    project_issue=sample_review_issue(location="src/alpha/a.py:dispatch")), store=store)
            self.assertEqual(len(store.items), 1)
            self.assertEqual(again["filed"], [])
            self.assertTrue(again["reused"])
            self.assertIn("Re-observed by quality project review", store.items[0]["notes"])
            self.assertIn("src/alpha/a.py:dispatch", store.items[0]["notes"])

    def test_component_review_prompt_keeps_test_family_observations_after_many_others(self):
        observations = [
            {"family": "architecture", "category": "long-function",
             "location": f"src/alpha/a.py:{index}", "evidence": f"architecture filler {index}",
             "confidence": "high", "component_ids": ["alpha"]}
            for index in range(80)]
        observations.append({
            "family": "test-structure", "category": "assertion roulette",
            "location": "tests/test_a.py:test_a", "evidence": "TEST_STRUCTURE_MARKER evidence",
            "confidence": "high", "component_ids": ["alpha"]})
        observations.append({
            "family": "test-reliability", "category": "flaky test",
            "location": "tests/test_a.py:test_b", "evidence": "TEST_RELIABILITY_MARKER evidence",
            "confidence": "high", "component_ids": ["alpha"]})
        prompt = quality._component_review_prompt(
            Path("."), {"id": "alpha", "name": "Alpha", "score": 0.0},
            "component", "review-test-evidence", "skill", {"families": {}},
            observations, ["src/alpha/a.py", "tests/test_a.py"], "bundle")
        self.assertIn("TEST_STRUCTURE_MARKER", prompt)
        self.assertIn("TEST_RELIABILITY_MARKER", prompt)

    def test_review_bundle_fair_shares_budget_so_large_source_does_not_hide_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "src").mkdir()
            (repo / "tests").mkdir()
            (repo / "src" / "a.py").write_text("A" * 5000, encoding="utf-8")
            (repo / "tests" / "test_a.py").write_text("TEST_FILE_MARKER " * 100, encoding="utf-8")
            bundle, included, _omitted = quality._review_files_bundle(
                repo, ["src/a.py", "tests/test_a.py"], max_chars=600)
            self.assertIn("TEST_FILE_MARKER", bundle)
            self.assertEqual(len(included), 2)
            self.assertTrue(any(path.startswith("tests/test_a.py") for path in included))

    def test_quality_issue_dedupe_does_not_match_another_symbol_in_the_same_file(self):
        store = ReviewStore()
        store.create(title="Module docstring is stale", description="stale prose",
                     labels=["sofa:q-internal-issues"],
                     metadata={"sofa": {"origin": {"location": "src/sofa/runner.py:1"}}})
        self.assertIsNone(quality._find_existing_quality_issue(
            store, "Delivery result is untested", "independent evidence about missing test coverage",
            "src/sofa/runner.py:result / src/sofa/runner.py:bundle_for_step"))

    def test_quality_issue_dedupe_does_not_collapse_distinct_findings_at_one_location(self):
        store = ReviewStore()
        store.create(title="Decompose dispatch orchestration", description="dispatch mixes phases",
                     labels=["sofa:q-internal-issues"],
                     metadata={"sofa": {"origin": {"location": "src/sofa/runner.py:dispatch"}}})
        self.assertIsNone(quality._find_existing_quality_issue(
            store, "Dispatch crashes on a malformed created_at record",
            "independent evidence about the sort key crash",
            "src/sofa/runner.py:dispatch"))

    def test_quality_issue_dedupe_includes_in_progress_intake_issues(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality.scan_project(repo, now=1_700_000_000, model_call=review_model())
            store = ReviewStore()
            quality.run_daily_review(
                repo, now=1_700_000_100,
                model_call=review_model(issue=sample_review_issue(location="src/alpha/a.py:dispatch")),
                store=store)
            self.assertEqual(len(store.items), 1)
            row = store.items[0]
            row["status"] = "in_progress"
            self.assertEqual(quality._find_existing_quality_issue(
                store, row["title"], row["description"], "src/alpha/a.py:dispatch")["id"], row["id"])

    def test_daily_review_runs_all_perspectives_for_one_component_per_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality.scan_project(repo, now=1_700_000_000,
                                 model_call=smell_model(alpha_observations=3, beta_observations=0))
            store = ReviewStore()
            first = quality.run_daily_review(
                repo, now=1_700_000_100,
                model_call=review_model(issue=sample_review_issue()), store=store)
            self.assertEqual(first["component"], "alpha")
            self.assertEqual(first["status"], "completed")
            self.assertEqual(len(first["perspectives"]), len(quality.AREA_REVIEW_PERSPECTIVES))
            self.assertEqual(first["task"]["perspective"], quality.AREA_REVIEW_PERSPECTIVES[0])
            self.assertEqual(first["task"]["level"], "component")
            # All perspectives ran for alpha; the repeated finding is deduplicated into one issue.
            self.assertEqual(len(store.items), 1)
            self.assertEqual(len(first["filed"]), 1)
            self.assertEqual(len(first["reused"]), len(quality.AREA_REVIEW_PERSPECTIVES) - 1)
            state = json.loads((repo / ".sofa" / "quality" / "review-state.json").read_text())
            completed = state["daily"]["completed"]
            self.assertEqual(len([key for key in completed if key.startswith("alpha::")]),
                             len(quality.AREA_REVIEW_PERSPECTIVES))
            self.assertEqual(state["daily"]["last_run"]["component"], "alpha")
            # The next daily run advances to the second-lowest component, beta.
            second = quality.run_daily_review(repo, now=1_700_000_200,
                                              model_call=review_model(), store=store)
            self.assertEqual(second["component"], "beta")
            self.assertEqual(len(second["perspectives"]), len(quality.AREA_REVIEW_PERSPECTIVES))
            state = json.loads((repo / ".sofa" / "quality" / "review-state.json").read_text())
            completed = state["daily"]["completed"]
            self.assertEqual(len([key for key in completed if key.startswith("beta::")]),
                             len(quality.AREA_REVIEW_PERSPECTIVES))
            done = quality.run_daily_review(repo, now=1_700_001_000,
                                            model_call=review_model(), store=store)
            self.assertEqual(done["status"], "complete")
            self.assertIsNone(done["component"])

    def test_interrupted_daily_component_resumes_at_its_next_missing_perspective(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality.scan_project(repo, now=1_700_000_000,
                                 model_call=smell_model(alpha_observations=3, beta_observations=0))
            store = ReviewStore()
            calls = []
            failed_once = {"value": False}

            def flaky(prompt):
                if calls and not failed_once["value"]:
                    failed_once["value"] = True
                    raise RuntimeError("model unavailable")
                calls.append(prompt)
                return {"issues": [], "notes": ""}

            with self.assertRaises(RuntimeError):
                quality.run_daily_review(repo, now=1_700_000_100, model_call=flaky, store=store)
            state = json.loads((repo / ".sofa" / "quality" / "review-state.json").read_text())
            completed = state["daily"]["completed"]
            self.assertEqual(list(completed), ["alpha::" + quality.AREA_REVIEW_PERSPECTIVES[0]])
            calls.clear()
            resumed = quality.run_daily_review(repo, now=1_700_000_200, model_call=flaky, store=store)
            self.assertEqual(resumed["component"], "alpha")
            self.assertEqual(len(resumed["perspectives"]), len(quality.AREA_REVIEW_PERSPECTIVES) - 1)
            self.assertEqual(resumed["task"]["perspective"], quality.AREA_REVIEW_PERSPECTIVES[1])

    def test_refactoring_intake_evidence_fast_tracks(self):
        from sofa import improvements
        evidence = {"location": "src/alpha/a.py:dispatch",
                    "command": "python -m unittest tests.sofa.test_quality",
                    "expected": "one cohesive path", "observed": "duplicated path",
                    "revision": "a" * 40}
        meta = {"work_class": "refactoring", "intake_evidence": evidence}
        queue, step = improvements.intake_shortcut(meta, "refactoring", "classify-indirect")
        self.assertEqual((queue, step), ("refactoring", "classify-indirect"))
        self.assertEqual(meta["fast_track"]["kind"], "evidence")

    def test_quality_scheduler_fires_project_and_daily_reviews(self):
        class Store:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields

        profile = {"scheduling": {"triggers": [
            {"kind": "ready-work", "processes": "all", "also_on_startup": True},
            {"kind": "schedule", "at": "01:00", "name": "monthly-heatmap",
             "processes": ["code-quality-heatmap"], "note": "monthly on first day"},
            {"kind": "schedule", "at": "02:00", "name": "monthly-cross-cutting-scan",
             "processes": ["cross-cutting-review-scan"], "note": "monthly cross cutting"},
            {"kind": "schedule", "at": "06:00", "name": "daily-quality-scan",
             "processes": ["quality-review-scan"], "note": "daily until next heatmap"},
        ]}}
        processes = ["code-quality-heatmap", "cross-cutting-review-scan", "quality-review-scan"]
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality.scan_project(repo, now=1_700_000_000, model_call=review_model())
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(Path(tmp) / "state")
            try:
                store = Store()
                from datetime import datetime, timezone
                stamp = datetime(2024, 1, 1, 6, 30, tzinfo=timezone.utc).timestamp()
                fired = quality.fire_due_heatmap_scans(store, repo, profile, "a" * 40,
                                                        processes=processes, now=stamp)
                self.assertEqual(len(fired), 3)
                labels = {item["labels"][0] for item in store.items.values()}
                self.assertEqual(labels, {
                    "sofa:step:code-quality-heatmap.compute-heatmap",
                    "sofa:step:cross-cutting-review-scan.monthly-cross-cutting-review",
                    "sofa:step:quality-review-scan.rank-quality-areas",
                })
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=processes, now=stamp + 60), [])
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous


class QualityCliTests(unittest.TestCase):
    def test_cli_scan_and_report_run_on_demand(self):
        import contextlib
        import io
        from sofa import project

        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            out = io.StringIO()
            progress = io.StringIO()
            with mock.patch("sofa.quality.default_model_call",
                            return_value=smell_model(alpha_observations=1)), \
                    mock.patch("sys.argv", ["sofa", "quality", "scan", str(repo), "--json"]), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(progress):
                self.assertEqual(project.main(), 0)
            snapshot = json.loads(out.getvalue())
            self.assertEqual({c["id"] for c in snapshot["components"]}, {"alpha", "beta"})
            progress_text = progress.getvalue()
            self.assertIn("quality scan: found 2 components", progress_text)
            self.assertIn("scanning for smell architecture", progress_text)
            self.assertIn("scanning for smell implementation", progress_text)
            self.assertIn("component alpha", progress_text)
            self.assertIn("scoring 2 components", progress_text)
            self.assertIn("quality scan complete: 2 components", progress_text)
            self.assertIsNone(quality.active_scan_status(repo))
            report_out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "quality", "report", str(repo)]), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(report_out):
                self.assertEqual(project.main(), 0)
            self.assertIn("Current quality heatmap", report_out.getvalue())
            html_out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "quality", "report", str(repo), "--format=html"]), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(html_out):
                self.assertEqual(project.main(), 0)
            self.assertTrue(html_out.getvalue().startswith("<!doctype html>"))
            self.assertIn("Code quality heatmap", html_out.getvalue())
            # A fresh project without a snapshot reports a clear refusal.
            empty = Path(tmp) / "empty"
            empty.mkdir()
            _git(empty, "init", "-q")
            err = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "quality", "report", str(empty)]), \
                    contextlib.redirect_stderr(err):
                self.assertEqual(project.main(), 1)
            self.assertIn("no quality snapshot", err.getvalue())

    def test_controller_status_reports_an_active_command_line_quality_scan(self):
        import time
        from sofa import controller

        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(tmp)
            quality_dir = repo / ".sofa" / "quality"
            quality_dir.mkdir(parents=True)
            (quality_dir / "scan-status.json").write_text(json.dumps({
                "schema": 1, "pid": os.getpid(), "started_at": "2026-12-20T00:00:00Z",
                "updated_at": "2026-12-20T00:00:01Z", "revision": "a" * 40,
                "message": "scanning for smell implementation (map-implementation-smells) in component alpha",
            }))
            fake = controller.Controller.__new__(controller.Controller)
            fake.repo = repo
            fake.env = {}
            fake.steps = {}
            fake.workers = {}
            fake.unavailable = {}
            fake.started = time.monotonic()
            fake.draining = False
            fake.error = None
            fake.route_saturated = {}
            fake.trigger_status = lambda: []
            data = fake.status()
            self.assertEqual(data["quality_scan"]["message"],
                             "scanning for smell implementation (map-implementation-smells) in component alpha")
            self.assertEqual(data["quality_scan"]["pid"], os.getpid())


class QualitySchedulingTests(unittest.TestCase):
    def test_quality_process_is_emitted_as_compute_worker_outside_planning_order(self):
        profile = {
            "project": "sofa",
            "processes": [
                {"name": "code-quality-heatmap", "in": [],
                 "graph": "compute-heatmap", "out": "closed-successful"},
            ],
            "steps": {"compute-heatmap": {"mechanism": "compute"}},
            "scheduling": {"planning_order": ["improvement-review.review-file-memory"]},
        }
        template = {"profile": "sofa", "processes": ["code-quality-heatmap"]}
        bindings = project_planner.Bindings({"timeout": 60}, profile, {}, {}, "stamp", "sofa", "sofa")
        with mock.patch.object(project_planner, "bindings", return_value=bindings), \
                mock.patch.object(project_planner, "project_models", return_value={}):
            emitted = project_planner.steps(None, {"models": {}, "skills": {}}, template)
        spec = emitted["code-quality-heatmap.compute-heatmap"]
        self.assertNotIn("queue", spec)
        self.assertNotIn("cursor", spec)
        self.assertIsNone(spec["next"])
        self.assertTrue(str(spec["command"][-2]).endswith("quality_scan.py"))
        self.assertEqual(spec["command"][-1], "--scan")

    def test_smell_skills_cover_metrics_loops_seams_and_coverage(self):
        root = Path(__file__).resolve().parents[2]
        smell_dir = root / "config" / "skills" / "smell"

        def normalized(path):
            return " ".join(path.read_text(encoding="utf-8").split()).lower()

        implementation = normalized(smell_dir / "map-implementation-smells" / "SKILL.md")
        coordinator = normalized(smell_dir / "map-code-smells" / "SKILL.md")
        reliability = normalized(smell_dir / "map-test-reliability-smells" / "SKILL.md")
        catalog = normalized(root / "docs" / "reference" / "code-smells.md")
        for needle in ("cyclomatic complexity", "ccn", "function length", "parameter count", "nesting depth",
                       "raw loop", "extract-function", "static-analysis warning", "comments should explain why"):
            self.assertIn(needle, implementation)
        for needle in ("test coverage", "compiler", "cyclomatic complexity", "function length",
                       "blast radius", "measured", "unknown"):
            self.assertIn(needle, coordinator)
        for needle in ("behavior coverage", "coverage", "characterization", "unknown"):
            self.assertIn(needle, reliability)
        for needle in ("high cyclomatic complexity", "loops / raw loops", "comment as deodorant",
                       "unverified behavior", "small behavior-preserving"):
            self.assertIn(needle, catalog)
        prompt = quality._smell_prompt(
            "implementation", "map-implementation-smells", implementation, coordinator,
            "component alpha", [{"path": "alpha.py", "lines": 1, "text": "def a():\n    return 1\n"}])
        self.assertIn("cyclomatic complexity/ccn", prompt.lower())
        refactor = normalized(root / "config" / "skills" / "process" / "generate-refactoring" / "SKILL.md")
        for needle in ("behavior-preserving", "blast radius", "migration path", "characterization",
                       "prevent the old pattern"):
            self.assertIn(needle, refactor)

    def test_default_workflow_enables_heatmap_for_init(self):
        resolved = resolve_workflow(Path(__file__).resolve().parents[2] / "config" / "workflows" /
                                    "default.json")
        for process in ("code-quality-heatmap", "quality-review-scan", "cross-cutting-review-scan"):
            self.assertIn(process, resolved["processes"])
        from sofa.profile import load_profile
        p, _ = load_profile(name="sofa")
        self.assertIn("map-code-smells", p["smell_skills"])
        self.assertIn("map-implementation-smells", p["smell_skills"])

    def test_review_processes_are_emitted_as_compute_workers(self):
        profile = {
            "project": "sofa",
            "processes": [
                {"name": "quality-review-scan", "in": [], "out": "internal-issues",
                 "graph": "rank-quality-areas -> select-review-skill -> review-quality-area -> file-quality-issue"},
                {"name": "cross-cutting-review-scan", "in": [], "out": "internal-issues",
                 "graph": "monthly-cross-cutting-review -> file-quality-issue"},
            ],
            "steps": {
                "rank-quality-areas": {"mechanism": "model", "skill": "review-change-coordinator", "cost": "m"},
                "select-review-skill": {"mechanism": "model", "skill": "review-change-coordinator", "cost": "s"},
                "review-quality-area": {"mechanism": "model", "skill": "review-change-coordinator", "cost": "m"},
                "file-quality-issue": {"mechanism": "model", "skill": "generate-refactoring", "cost": "s"},
                "monthly-cross-cutting-review": {"mechanism": "model", "skill": "review-change-coordinator", "cost": "m"},
            },
            "scheduling": {},
        }
        template = {"profile": "sofa", "processes": ["quality-review-scan", "cross-cutting-review-scan"]}
        bindings = project_planner.Bindings({"timeout": 60}, profile, {}, {}, "stamp", "sofa", "sofa")
        with mock.patch.object(project_planner, "bindings", return_value=bindings), \
                mock.patch.object(project_planner, "project_models", return_value={}):
            emitted = project_planner.steps(None, {"models": {}, "skills": {}}, template)
        daily = emitted["quality-review-scan.rank-quality-areas"]
        project = emitted["cross-cutting-review-scan.monthly-cross-cutting-review"]
        self.assertEqual(daily["command"][-2:], ["--review", "daily"])
        self.assertEqual(project["command"][-2:], ["--review", "project"])
        self.assertNotIn("queue", daily)
        self.assertNotIn("queue", project)

    def test_pending_daily_review_suppresses_next_day_fire(self):
        from datetime import datetime, timezone

        class Store:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields

            def list(self, **kwargs):
                return list(self.items.values())

            def close(self, item_id, reason):
                self.items[item_id]["status"] = "closed"

        profile = {"scheduling": {"triggers": [
            {"kind": "schedule", "at": "06:00", "name": "daily-quality-scan",
             "processes": ["quality-review-scan"], "note": "daily until next heatmap"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            quality_dir = repo / ".sofa" / "quality"
            quality_dir.mkdir(parents=True)
            (quality_dir / "latest.json").write_text(json.dumps({
                "schema": 1, "revision": "a" * 40, "generated_at": "2023-11-14T02:57:34Z",
                "component_map": {"origin": "structural", "components": 0, "hash": "h"},
                "components": [], "observations": [], "scan": {"errors": []},
            }), encoding="utf-8")
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(Path(tmp) / "state")
            try:
                store = Store()
                day1 = datetime(2023, 11, 14, 6, 0, tzinfo=timezone.utc).timestamp()
                self.assertEqual(len(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"], now=day1)), 1)
                day2 = datetime(2023, 11, 15, 6, 0, tzinfo=timezone.utc).timestamp()
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"], now=day2), [])
                self.assertEqual(len(store.items), 1)
                next(iter(store.items.values()))["status"] = "closed"
                day3 = datetime(2023, 11, 16, 6, 0, tzinfo=timezone.utc).timestamp()
                self.assertEqual(len(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"], now=day3)), 1)
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous

    def test_daily_first_review_fires_immediately_on_the_heatmap_day(self):
        from datetime import datetime, timezone

        class Store:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields

        profile = {"scheduling": {"triggers": [
            {"kind": "schedule", "at": "06:00", "name": "daily-quality-scan",
             "processes": ["quality-review-scan"], "note": "daily until next heatmap"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            quality_dir = repo / ".sofa" / "quality"
            quality_dir.mkdir(parents=True)
            (quality_dir / "latest.json").write_text(json.dumps({
                "schema": 1, "revision": "a" * 40, "generated_at": "2023-11-14T02:57:34Z",
                "component_map": {"origin": "structural", "components": 0, "hash": "h"},
                "components": [], "observations": [], "scan": {"errors": []},
            }), encoding="utf-8")
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(Path(tmp) / "state")
            try:
                store = Store()
                early_same_day = datetime(2023, 11, 14, 5, 0, tzinfo=timezone.utc).timestamp()
                first = quality.fire_due_heatmap_scans(store, repo, profile, "a" * 40,
                                                       processes=["quality-review-scan"],
                                                       now=early_same_day)
                self.assertEqual(len(first), 1)
                self.assertIn("sofa:step:quality-review-scan.rank-quality-areas",
                              store.items[first[0]]["labels"])
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"],
                    now=early_same_day + 1800), [])
                next_day_early = datetime(2023, 11, 15, 5, 0, tzinfo=timezone.utc).timestamp()
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"],
                    now=next_day_early), [])
                next_day_scheduled = datetime(2023, 11, 15, 6, 0, tzinfo=timezone.utc).timestamp()
                second = quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, processes=["quality-review-scan"],
                    now=next_day_scheduled)
                self.assertEqual(len(second), 1)
                self.assertNotEqual(first[0], second[0])
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous

    def test_monthly_schedule_fires_once_per_month_first_day(self):
        class Store:
            def __init__(self):
                self.items = {}

            def issue(self, item_id):
                if item_id not in self.items:
                    raise KeyError(item_id)
                return self.items[item_id]

            def create(self, **fields):
                self.items[fields["id"]] = fields

        profile = {"scheduling": {"triggers": [
            {"kind": "schedule", "at": "01:00", "name": "monthly-heatmap",
             "processes": ["code-quality-heatmap"], "note": "monthly on first day"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(Path(tmp) / "state")
            try:
                store = Store()
                # 2024-01-01 01:00 UTC and same day later -> one fire.
                first = quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, now=1704070800.0)
                self.assertEqual(len(first), 1)
                self.assertIn("sofa:step:code-quality-heatmap.compute-heatmap",
                              store.items[first[0]]["labels"])
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, now=1704074400.0), [])
                # Not the first day -> no fire.
                self.assertEqual(quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, now=1704157200.0), [])
                # Next month first day -> new fire.
                second = quality.fire_due_heatmap_scans(
                    store, repo, profile, "a" * 40, now=1706752800.0)
                self.assertEqual(len(second), 1)
                self.assertNotEqual(first[0], second[0])
                self.assertNotIn("sofa:q-internal-issues", store.items[second[0]]["labels"])
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous


if __name__ == "__main__":
    unittest.main()


class ModelJsonRecoveryTests(unittest.TestCase):
    def test_literal_control_character_in_string_is_recovered(self):
        value = quality._parse_model_json('{"summary": "line one\nline two", "score": 7}')
        self.assertEqual(value, {"summary": "line one\nline two", "score": 7})

    def test_default_model_call_reasks_same_conversation_after_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            state = repo / ".sofa"
            state.mkdir()
            (state / "operator.json").write_text("{}", encoding="utf-8")
            responses = [
                {"choices": [{"message": {"content": '{"summary": "ok" "missing": }'}}]},
                {"choices": [{"message": {"content": '{"summary": "repaired"}'}}]},
            ]
            calls = []

            def fake_json(url, headers, payload, timeout):
                calls.append(payload)
                return responses.pop(0), {}

            with mock.patch("sofa.project_config.load_workflow",
                            return_value=({"models": {}}, None, None)), \
                    mock.patch("sofa.project_config.project_models",
                                return_value={"planner": "deepseek/deepseek-v4.1-flash-1214"}), \
                    mock.patch("sofa.project_config.state_dir", return_value=state), \
                    mock.patch("sofa.project_config.local_file", side_effect=lambda root, *parts: root.joinpath(*parts)), \
                    mock.patch("sofa.project_config.read_json",
                                return_value={"model": "deepseek/deepseek-v4.1-flash-1214",
                                              "base": "https://gateway.example/v1"}), \
                    mock.patch("sofa.gateway_optimizer.current", return_value="speed"), \
                    mock.patch("sofa.quality.local_json", side_effect=fake_json):
                call = quality.default_model_call(repo)
                result = call("Return JSON")

            self.assertEqual(result, {"summary": "repaired"})
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[1]["messages"][0]["content"], "Return JSON")
            self.assertEqual(calls[1]["messages"][1]["role"], "assistant")
            self.assertIn("not valid JSON", calls[1]["messages"][2]["content"])
            self.assertIn("Restate", calls[1]["messages"][2]["content"])
