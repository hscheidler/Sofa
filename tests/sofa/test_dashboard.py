"""Pre-implementation guards for the dashboard core change (sofa-0647d04d).

Pins the documented contract of the new ``sofa.dashboard`` module:

- ``build(store, ledger_path, log_dir, project)`` is pure: it reads the
  issues once via ``store.list()`` and only reads otherwise.
- queues are counted from the ``sofa:q-<name>`` label (src/sofa/storage.py:88)
- steps are counted from the ``sofa:next-<step>`` label, else the
  ``sofa:step-pending`` label (src/sofa/storage.py:94-96), else the
  ``sofa.next_step`` metadata key; an issue is counted once.
- the module must not use the network and must never write.

Until ``src/sofa/dashboard.py`` exists this module fails to import. That is
the documented red/absent state before the change (criterion
C-backlog-grouping), not a defect.
"""

import re
import unittest
from pathlib import Path

from sofa.dashboard import build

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
