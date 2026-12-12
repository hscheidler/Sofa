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
import unittest
from pathlib import Path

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
