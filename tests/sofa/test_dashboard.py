"""Pre-implementation guards for the dashboard core change (sofa-0647d04d).

Pins the documented contract of the new ``sofa.dashboard`` module:

- ``build(store, ledger_path, log_dir, project)`` is pure: it reads the
  issues once via ``store.list()`` and only reads otherwise.
- queues are counted from the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- steps are counted from the ``sofa:next-<step>`` label, else the
  ``sofa:step-pending`` label (src/sofa/storage.py:94-96), else the
  ``sofa.next_step`` metadata key; an issue is counted once.
- the module must not use the network and must never write.

Until ``src/sofa/dashboard.py`` exists each guard below fails on its own
case, not the whole module at import time. The import lives in the ``_build``
helper so the runner can attribute the red state to the guard it names
(criterion C-backlog-grouping); that red state is not a defect.
"""

import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_DASHBOARD = Path(__file__).resolve().parents[2] / "src" / "sofa" / "dashboard.py"

_NETWORK = re.compile(r"socket|http\.server|bind\(|urlopen|requests\.")
_WRITES = re.compile(
    r"store\.(create|update|close)"
    r"|sqlite3\.connect\((?![^)]*mode=ro)"
    r"|\.write_text\(|\.write_bytes\("
)


class _Issue:
    """Issue protocol build consumes: a labels list and a metadata dict."""

    def __init__(self, labels, metadata):
        self.labels = labels
        self.metadata = metadata


class _FakeStore:
    """Fake store: replays the given issues and counts list() calls."""

    def __init__(self, issues):
        self._issues = issues
        self.list_calls = 0

    def list(self):
        self.list_calls += 1
        return list(self._issues)


def _build(store):
    # Imported here, not at module scope: with ``sofa.dashboard`` absent each
    # guard fails on its own case (C-backlog-grouping red-before proof) instead
    # of the loader reporting a single import failure for the module.
    from sofa.dashboard import build

    return build(store, Path("ledger.jsonl"), Path("logs"), {"name": "chufu"})


class BacklogTests(unittest.TestCase):
    """Guards for the dashboard core; each comment names its criterion."""

    def test_queue_count_comes_from_the_sofa_q_label(self):
        # C-backlog-grouping: queue counted from the sofa:q- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog"], {}),
                _Issue(["sofa:q-ops"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["queues"], {"backlog": 2, "ops": 1})

    def test_step_count_comes_from_the_sofa_next_label(self):
        # C-backlog-grouping: step counted from the sofa:next- label.
        store = _FakeStore(
            [
                _Issue(["sofa:q-backlog", "sofa:next-implement"], {}),
                _Issue(["sofa:q-backlog", "sofa:next-review"], {}),
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1, "review": 1})

    def test_step_pending_label_and_metadata_fallback_count_once(self):
        # C-backlog-grouping: step-pending label wins and the metadata
        # fallback must not count the same issue a second time.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"step-pending": 1})

    def test_metadata_next_step_is_the_fallback_without_step_labels(self):
        # C-backlog-grouping: metadata sofa.next_step is the last fallback.
        store = _FakeStore(
            [_Issue(["sofa:q-backlog"], {"sofa.next_step": "verify"})]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"verify": 1})

    def test_issues_are_read_once_via_store_list(self):
        # C-backlog-grouping / C-readonly-diff: read issues exactly once.
        store = _FakeStore([_Issue(["sofa:q-backlog"], {})])
        _build(store)
        self.assertEqual(store.list_calls, 1)

    def test_dashboard_module_has_no_network_code(self):
        # C-no-network: no socket, http.server, bind(, urlopen, requests.
        source = _DASHBOARD.read_text(encoding="utf-8")
        match = _NETWORK.search(source)
        self.assertIsNone(match, "dashboard.py must not touch the network")

    def test_dashboard_module_never_writes(self):
        # C-readonly-diff: no store.create/update/close, no sqlite open
        # without mode=ro, no Path.write_text/write_bytes.
        source = _DASHBOARD.read_text(encoding="utf-8")
        match = _WRITES.search(source)
        self.assertIsNone(match, "dashboard.py must stay read-only")

    def test_next_step_label_wins_over_step_pending_and_metadata(self):
        # Finding 9101ff48: sofa:next- beats sofa:step-pending and the
        # metadata fallback; the issue is counted once, under the next- step.
        store = _FakeStore(
            [
                _Issue(
                    ["sofa:q-backlog", "sofa:next-implement", "sofa:step-pending"],
                    {"sofa.next_step": "verify"},
                )
            ]
        )
        data = _build(store)
        self.assertEqual(data["steps"], {"implement": 1})
        self.assertEqual(data["issues"], 1)

    def test_render_prints_populated_tables(self):
        # Finding 7535a87a: render() text output for a populated mapping.
        from sofa.dashboard import render

        data = {
            "project": "chufu",
            "queues": {"backlog": 2},
            "steps": {"implement": 1},
        }
        text = render(data)
        self.assertEqual(text.splitlines()[0], "Sofa dashboard: chufu")
        self.assertIn("backlog", text)
        self.assertIn("implement", text)
        self.assertTrue(text.endswith("\n"), "render ends with a newline")
        self.assertFalse(text.endswith("\n\n"), "render has no trailing blank line")
        self.assertEqual(text, text.rstrip("\n") + "\n")

    def test_render_reports_empty_counts_and_unknown_project(self):
        # Finding 7535a87a: empty queues/steps branch and project fallback.
        from sofa.dashboard import render

        text = render({"project": None, "queues": {}, "steps": {}})
        self.assertIn("Sofa dashboard: unknown", text)
        self.assertIn("No queue counts.", text)
        self.assertIn("No step counts.", text)
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(text.endswith("\n\n"))


class ActiveStepTests(unittest.TestCase):
    """Guards for the controller status view; each comment names its criterion.

    Red before implementation (the criteria mark the behaviour absent today).
    Seams pinned here: ``build`` takes the repository as the ``repo`` keyword,
    reads the controller status through the ``sofa.controller.request`` module
    attribute (src/sofa/controller.py:161) and the ledger through
    ``sofa.report._ledger`` (src/sofa/report.py:101); both are patched here.
    """

    def test_a_none_status_renders_controller_stopped(self):
        # C-active-stopped: request returns None -> "controller stopped",
        # no crash.
        from sofa.dashboard import build, render

        ledger = {"requests": [], "runs": []}
        with mock.patch("sofa.controller.request", return_value=None) as request:
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        request.assert_called_once()
        self.assertEqual(data["controller"], "controller stopped")
        self.assertIn("controller stopped", render(data))

    def test_a_raising_request_renders_controller_unreachable(self):
        # Fallback pinned: only the documented None contract means "stopped";
        # an exception is a distinct state and the build does not crash.
        from sofa.dashboard import build, render

        ledger = {"requests": [], "runs": []}
        with mock.patch(
            "sofa.controller.request", side_effect=RuntimeError("timeout")
        ):
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["controller"], "controller unreachable")
        self.assertEqual(data["active_steps"], [])
        text = render(data)
        self.assertIn("controller unreachable", text)
        self.assertNotIn("controller stopped", text)

    def test_active_steps_render_issue_id_and_absolute_step_log(self):
        # C-active-transcript: entry carries the issue id and the step_log
        # path resolved to an absolute path under the repo.
        from sofa.dashboard import build, render

        status = {
            "active_steps": [
                {"issue": "sofa-abc123", "step_log": "logs/run-1/step.log"}
            ]
        }
        ledger = {"requests": [], "runs": []}
        with mock.patch("sofa.controller.request", return_value=status):
            with mock.patch("sofa.report._ledger", return_value=ledger):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        entry = data["active_steps"][0]
        self.assertEqual(entry["issue"], "sofa-abc123")
        step_log = Path(entry["step_log"])
        self.assertTrue(step_log.is_absolute(), "step_log must be absolute")
        self.assertEqual(step_log.parent.name, "run-1")
        self.assertEqual(step_log.name, "step.log")
        self.assertIn("sofa-abc123", render(data))
        self.assertIn(entry["step_log"], render(data))


class LedgerTests(unittest.TestCase):
    """Guard for the ledger figures (C-ledger-figures).

    The fake ledger mirrors ``report._ledger``: chronological ``requests``
    with pico-USD ``cost``, ``runs`` with ``state`` and ``error_class``.
    Figures: spend = sum(cost) / 1e12; done/failed from runs.state; failures
    grouped by runs.error_class; retries = sofa:retry labels on issues plus
    failed runs (src/sofa/planning.py:636-642).
    """

    def test_ledger_figures_come_from_the_read_only_ledger(self):
        from sofa.dashboard import build, render

        ledger = {
            "requests": [
                {"cost": 3_000_000_000_000},
                {"cost": 1_000_000_000_000},
            ],
            "runs": [
                {"state": "done"},
                {"state": "done"},
                {"state": "failed", "error_class": "sofa:transient"},
            ],
        }
        store = _FakeStore([_Issue(["sofa:q-backlog", "sofa:retry"], {})])
        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", return_value=ledger
            ) as ledger_reader:
                data = build(
                    store,
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        ledger_reader.assert_called_once_with(Path("ledger.jsonl"))
        figures = data["ledger"]
        self.assertEqual(figures["spend"], 4.0)
        self.assertEqual(figures["done"], 2)
        self.assertEqual(figures["failed"], 1)
        self.assertEqual(figures["failures"], {"sofa:transient": 1})
        self.assertEqual(figures["retries"], 2)
        text = render(data)
        self.assertIn("Ledger", text)
        self.assertIn("spend: 4.0", text)
        self.assertIn("done: 2", text)
        self.assertIn("failed: 1", text)
        self.assertIn("retries: 2", text)
        self.assertIn("sofa:transient", text)

    def test_unreadable_ledger_renders_a_marker_not_zero_figures(self):
        # Fallback pinned: a raising reader is a distinct state, never zero
        # figures that look like a valid empty project.
        from sofa.dashboard import build, render

        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", side_effect=RuntimeError("ledger locked")
            ):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["ledger_error"], "ledger locked")
        self.assertEqual(data["recent"], [])
        text = render(data)
        self.assertIn("ledger unreadable: ledger locked", text)
        self.assertNotIn("spend:", text)
        self.assertNotIn("done:", text)

    def test_non_mapping_ledger_renders_the_unreadable_marker(self):
        # Fallback pinned: a reader that returns no mapping is unreadable too.
        from sofa.dashboard import build, render

        with mock.patch("sofa.controller.request", return_value=None):
            with mock.patch(
                "sofa.report._ledger", return_value=["not", "a", "mapping"]
            ):
                data = build(
                    _FakeStore([]),
                    Path("ledger.jsonl"),
                    Path("logs"),
                    {"name": "chufu"},
                    repo="/tmp/repo",
                )
        self.assertEqual(data["recent"], [])
        self.assertIn("ledger unreadable:", render(data))


class ReadOnlyTests(unittest.TestCase):
    """Guard for read-only ledger access (C-ledger-readonly)."""

    def test_dashboard_build_leaves_the_ledger_file_untouched(self):
        # Ledger bytes and mtime unchanged after build; the ledger is reached
        # only through report._ledger (patched here; ?mode=ro lives inside it).
        from sofa.dashboard import build

        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "ledger.sqlite3"
            ledger_path.write_bytes(b"ledger-bytes")
            mtime_before = ledger_path.stat().st_mtime_ns
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch(
                    "sofa.report._ledger", return_value={"requests": [], "runs": []}
                ):
                    build(
                        _FakeStore([]),
                        ledger_path,
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(ledger_path.read_bytes(), b"ledger-bytes")
            self.assertEqual(ledger_path.stat().st_mtime_ns, mtime_before)


class RecentTests(unittest.TestCase):
    """Guard for the recent-runs view (C-recent-view).

    The ledger's ``runs`` list is chronological; the dashboard renders the
    last N runs newest-first, synthesized in memory: no file may appear
    anywhere under the state directory.
    """

    def test_recent_runs_are_synthesized_and_nothing_is_written(self):
        from sofa.dashboard import build, render

        ledger = {
            "requests": [],
            "runs": [
                {"id": "run-1", "state": "done"},
                {"id": "run-2", "state": "failed"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            before = sorted(str(path) for path in Path(tmp).rglob("*"))
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch("sofa.report._ledger", return_value=ledger):
                    data = build(
                        _FakeStore([]),
                        Path(tmp) / "ledger.sqlite3",
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(
                [run["id"] for run in data["recent"]], ["run-2", "run-1"]
            )
            self.assertEqual(data["recent"][0]["state"], "failed")
            self.assertIn("run-2", render(data))
            after = sorted(str(path) for path in Path(tmp).rglob("*"))
            self.assertEqual(after, before)

    def test_recent_runs_keep_only_the_newest_limit(self):
        # C-recent-view tail boundary: more runs than RECENT_LIMIT render
        # exactly the last RECENT_LIMIT, newest first, and still write nothing.
        from sofa.dashboard import RECENT_LIMIT, build, render

        runs = [{"id": f"run-{index}", "state": "done"} for index in range(1, 8)]
        ledger = {"requests": [], "runs": runs}
        with tempfile.TemporaryDirectory() as tmp:
            before = sorted(str(path) for path in Path(tmp).rglob("*"))
            with mock.patch("sofa.controller.request", return_value=None):
                with mock.patch("sofa.report._ledger", return_value=ledger):
                    data = build(
                        _FakeStore([]),
                        Path(tmp) / "ledger.sqlite3",
                        Path(tmp) / "logs",
                        {"name": "chufu"},
                        repo=tmp,
                    )
            self.assertEqual(len(runs), 7)
            self.assertEqual(RECENT_LIMIT, 5)
            self.assertEqual(
                [run["id"] for run in data["recent"]],
                ["run-7", "run-6", "run-5", "run-4", "run-3"],
            )
            text = render(data)
            self.assertIn("run-7", text)
            self.assertNotIn("run-1 ", text)
            self.assertNotIn("run-2 ", text)
            after = sorted(str(path) for path in Path(tmp).rglob("*"))
            self.assertEqual(after, before)
