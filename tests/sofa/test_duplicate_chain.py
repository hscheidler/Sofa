"""Sensor: duplicate-chain collapse during planning project replay.

Red pre-state: this file was absent before the change; the recorded
reproduction observation is ``ERROR: test_duplicate_chain
(unittest.loader._FailedTest)``. That loader error came from an earlier draft
calling ``planning.project(store, [ ... ])``: the real contract is
``project(store, iid, run, actor, trace, pin, out)`` (``sofa/planning.py:project``)
over a store exposing ``issue``, ``native``, ``link``, ``request`` and
``workspace``. This file now drives that contract.

State against unmodified ``sofa/``: the module loads and runs;
``test_second_dedupe_repoints_existing_duplicates`` and
``test_no_duplicate_of_duplicate_invariant`` FAIL because ``sofa-34v7`` stays a
duplicate of the duplicate ``sofa-sfhu`` (the dedupe branch of
``sofa/planning.py:project`` re-points nothing); ``test_replay_idempotent``,
``test_open_original_unchanged`` and ``test_cycle_refused`` pass and stay green
as guards on the fix.

Against the collapse branch in ``sofa/planning.py:project`` all five tests pass:
the second dedupe re-points ``sofa-34v7`` at ``sofa-t1sr``, merges both ids into
``sofa-t1sr``'s ``duplicate_sources`` and drops ``sofa-sfhu``'s copy of them.
Removing that re-point loop must turn the chain collapse and the projection-time
invariant red again; the other three stay green.

Assertions below are fixed sensors; the implementation must not edit them. A red
run must surface as test failures in this module, never as a loader traceback.
Deliverable of task sofa-4e8e69dd584e19f744ef044a3adaac35: this sensor plus
the co-delivered collapse edits in ``sofa/planning.py`` (a listed task
touchpoint), operator-approved for merge.

Protected sensor: assertions, fixtures and helper checks stay byte-identical; the
collapse fix lives in ``sofa/planning.py`` inside ``project``'s dedupe branch.
"""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from sofa.planning import Refused, project

ACTOR = "operator"
RUN = "run-dedupe"
TRACE = "trace-dedupe"


class Store:
    """Fixture store exposing the surface ``sofa.planning.project`` drives.

    ``project`` reads an item through ``issue`` (the real Beads client re-parses
    JSON per call, hence the deep copy), writes labels, metadata and status
    through ``native('update', ...)``, compares edges through
    ``request('GET', 'dependencies', issue_id=...)``, adds the ``duplicates``
    link through ``link`` and needs a real ``workspace`` for the planning lock
    file. Because ``issue`` returns a copy, a projection that raises ``Refused``
    half-way cannot leave metadata behind.
    """

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        (workspace / ".beads").mkdir(parents=True, exist_ok=True)
        self.items: dict[str, dict] = {}
        self.links: list[tuple[str, str, str]] = []

    def add_item(self, item_id: str, *, description: str = "", status: str = "open",
                 assignee: str = "") -> None:
        self.items[item_id] = {"id": item_id, "title": item_id, "description": description,
                               "status": status, "assignee": assignee, "labels": [],
                               "metadata": {"sofa": {}}}

    def item(self, item_id: str) -> dict:
        return self.items[item_id]

    def issue(self, item_id: str) -> dict:
        return copy.deepcopy(self.items[item_id])

    def add_link(self, src: str, kind: str, dst: str) -> None:
        self.links.append((src, kind, dst))

    def remove_link(self, src: str, kind: str, dst: str) -> None:
        link = (src, kind, dst)
        if link in self.links:
            self.links.remove(link)

    def link(self, src: str, dst: str, kind: str = "duplicates") -> None:
        self.add_link(src, kind, dst)

    def request(self, method: str, resource: str, **params: object) -> dict:
        if (method, resource) != ("GET", "dependencies"):
            raise AssertionError(f"unexpected store request: {method} {resource}")
        iid = params["issue_id"]
        return {"items": [{"depends_on_id": dst, "type": kind}
                          for src, kind, dst in self.links if src == iid]}

    def native(self, *args: str) -> str:
        tokens = [str(arg) for arg in args]
        command = tokens.pop(0)
        if command == "close":
            iid = tokens[0]
            self.items[iid]["status"] = "closed"
            return json.dumps(self.items[iid])
        if command != "update":
            raise AssertionError("unexpected store command: " + command)
        return self._update(tokens)

    def _update(self, tokens: list[str]) -> str:
        iid, rest = tokens[0], tokens[1:]
        stored = self.items[iid]
        metadata = None
        added: list[str] = []
        removed: list[str] = []
        flags: dict[str, str] = {}
        while rest:
            token = rest.pop(0)
            if token == "--metadata":
                metadata = json.loads(rest.pop(0))
            elif token == "--add-label":
                added.append(rest.pop(0))
            elif token == "--remove-label":
                removed.append(rest.pop(0))
            elif token.startswith("--"):
                flags[token[2:]] = rest.pop(0) if rest else ""
            else:
                raise AssertionError("unexpected update argument: " + token)
        if "if-status" in flags and stored["status"] != flags["if-status"]:
            raise AssertionError("planning claim lost: status")
        if "if-assignee" in flags and stored["assignee"] != flags["if-assignee"]:
            raise AssertionError("planning claim lost: assignee")
        if "assignee" in flags:
            stored["assignee"] = flags["assignee"]
        if "status" in flags:
            stored["status"] = flags["status"]
        if metadata is not None:
            stored["metadata"] = metadata
        for label in removed:
            if label in stored["labels"]:
                stored["labels"].remove(label)
        for label in added:
            if label not in stored["labels"]:
                stored["labels"].append(label)
        return json.dumps(stored)


def _sofa(item: dict) -> dict:
    return item.setdefault("metadata", {}).setdefault("sofa", {})


def _duplicate_of(item: dict):
    return _sofa(item).get("duplicate_of")


def _duplicate_sources(item: dict) -> dict:
    return _sofa(item).get("duplicate_sources", {})


def _edges(store: Store) -> list[tuple[str, str, str]]:
    return sorted(link for link in store.links if link[1] == "duplicates")


def _dedupe_pin() -> dict:
    """The minimal pin a dedupe projection reads.

    ``project`` uses the step name, the routing queue and the next step, the
    process version stamped on the item, the process name inside the retry-label
    filter, and ``policy['ranks']['priority']`` only when the item already
    carries an assessment. No ``input_version`` is supplied, so the
    planning-input digest check is skipped.
    """
    return {"step": "dedupe", "process": "internal-defect", "queue": "dedupe",
            "next": "classify", "version": 1,
            "policy": {"ranks": {"priority": {"normal": 2}}, "class_queues": {}}}


class DuplicateChainTest(unittest.TestCase):
    def setUp(self) -> None:
        # ``planning.writer`` opens ``<workspace>/.beads/sofa-planning.lock``.
        self.workspace = Path(tempfile.mkdtemp(prefix="sofa-duplicate-chain-"))
        self.addCleanup(shutil.rmtree, self.workspace, True)

    def _store(self) -> Store:
        return Store(self.workspace)

    def _chain_store(self) -> Store:
        store = self._store()
        store.add_item("sofa-34v7", description="first duplicate")
        store.add_item("sofa-sfhu", description="second duplicate", status="in_progress",
                       assignee=ACTOR)
        store.add_item("sofa-t1sr", description="the original")
        store.add_link("sofa-34v7", "duplicates", "sofa-sfhu")
        _sofa(store.item("sofa-34v7"))["duplicate_of"] = "sofa-sfhu"
        _sofa(store.item("sofa-sfhu"))["duplicate_sources"] = {"sofa-34v7": "first duplicate"}
        store.add_link("sofa-sfhu", "duplicates", "sofa-t1sr")
        _sofa(store.item("sofa-sfhu"))["duplicate_of"] = "sofa-t1sr"
        _sofa(store.item("sofa-t1sr"))["duplicate_sources"] = {"sofa-sfhu": "second duplicate"}
        return store

    def _single_dedup_store(self) -> Store:
        store = self._store()
        store.add_item("O", description="the original")
        store.add_item("D", description="duplicate of O", status="in_progress", assignee=ACTOR)
        _sofa(store.item("D"))["duplicate_of"] = "O"
        store.add_link("D", "duplicates", "O")
        _sofa(store.item("O"))["duplicate_sources"] = {"D": "duplicate of O"}
        return store

    def _project(self, store: Store, duplicate: str, original: str) -> None:
        project(store, duplicate, RUN, ACTOR, TRACE, _dedupe_pin(),
                {"decision": "duplicate", "original": original, "compared": [original],
                 "evidence": "same wording and same scope as the original"})

    def _replay_second_dedupe(self, store: Store) -> None:
        self._project(store, "sofa-sfhu", "sofa-t1sr")

    def _assert_collapsed(self, store: Store) -> None:
        self.assertEqual(
            _edges(store),
            [
                ("sofa-34v7", "duplicates", "sofa-t1sr"),
                ("sofa-sfhu", "duplicates", "sofa-t1sr"),
            ],
        )
        self.assertIsNone(_duplicate_of(store.item("sofa-t1sr")))
        sources = _duplicate_sources(store.item("sofa-t1sr"))
        self.assertEqual(set(sources), {"sofa-34v7", "sofa-sfhu"})
        self.assertEqual(len(sources), 2)
        self.assertNotIn("sofa-34v7", _duplicate_sources(store.item("sofa-sfhu")))
        for item_id, item in store.items.items():
            target = _duplicate_of(item)
            if target is not None:
                self.assertIsNone(_duplicate_of(store.item(target)),
                                  f"{item_id} is a duplicate of duplicate {target}")

    def test_second_dedupe_repoints_existing_duplicates(self) -> None:
        store = self._chain_store()
        self._replay_second_dedupe(store)
        self._assert_collapsed(store)

    def test_replay_idempotent(self) -> None:
        store = self._chain_store()
        self._replay_second_dedupe(store)
        before_edges = _edges(store)
        before_sources = json.dumps(
            {item_id: _duplicate_sources(item) for item_id, item in store.items.items()},
            sort_keys=True,
        )
        self._replay_second_dedupe(store)
        self.assertEqual(_edges(store), before_edges)
        after_sources = json.dumps(
            {item_id: _duplicate_sources(item) for item_id, item in store.items.items()},
            sort_keys=True,
        )
        self.assertEqual(after_sources, before_sources)

    def test_open_original_unchanged(self) -> None:
        store = self._store()
        store.add_item("O", description="the original")
        store.add_item("D", description="duplicate of O", status="in_progress", assignee=ACTOR)
        _sofa(store.item("D"))["duplicate_of"] = "O"
        store.add_link("D", "duplicates", "O")
        self._project(store, "D", "O")
        self.assertEqual(_edges(store), [("D", "duplicates", "O")])
        self.assertEqual(_duplicate_sources(store.item("O")), {"D": "duplicate of O"})
        self.assertIsNone(_duplicate_of(store.item("O")))
        self.assertEqual(_duplicate_of(store.item("D")), "O")

    def test_cycle_refused(self) -> None:
        store = self._store()
        store.add_item("A", description="A duplicates B", status="in_progress", assignee=ACTOR)
        store.add_item("B", description="B duplicates A")
        _sofa(store.item("A"))["duplicate_of"] = "B"
        _sofa(store.item("B"))["duplicate_of"] = "A"
        # The cycle lives in duplicate_of only (A->B, B->A), as the criterion
        # states; no mutual duplicate_sources seeding is added on top, so the
        # fixture carries no second, unintended cyclic source graph.
        self.assertEqual(_duplicate_of(store.item("A")), "B")
        self.assertEqual(_duplicate_of(store.item("B")), "A")
        store.add_link("A", "duplicates", "B")
        store.add_link("B", "duplicates", "A")
        before_links = list(store.links)
        before_items = json.dumps(store.items, sort_keys=True)
        # Sensor hygiene: the contract under test is "projection raises Refused".
        # An unexpected exception thrown by the projection (for example a
        # recursion while walking the A->B/B->A duplicate_of cycle) is still a
        # failure of that contract, but it must surface as a clean FAIL naming
        # the wrong exception, not as a test ERROR.
        try:
            self._project(store, "A", "B")
        except Refused:
            pass
        except Exception as exc:
            self.fail(
                "projection raised "
                f"{type(exc).__name__} instead of Refused on a duplicate_of cycle: {exc}"
            )
        else:
            self.fail("projection accepted the duplicate_of cycle instead of raising Refused")
        self.assertEqual(store.links, before_links)
        self.assertEqual(json.dumps(store.items, sort_keys=True), before_items)

    def test_no_duplicate_of_duplicate_invariant(self) -> None:
        for name, build, replayed in (("chain", self._chain_store, True),
                                     ("single", self._single_dedup_store, False)):
            with self.subTest(fixture=name):
                store = build()
                if replayed:
                    self._replay_second_dedupe(store)
                for item_id, item in store.items.items():
                    target = _duplicate_of(item)
                    if target is None:
                        continue
                    self.assertIsNone(
                        _duplicate_of(store.item(target)),
                        f"{item_id} is a duplicate of duplicate {target}",
                    )
