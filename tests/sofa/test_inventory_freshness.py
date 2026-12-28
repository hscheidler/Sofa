"""Sensor: the verify-done context must carry a freshly collected inventory.

``Worker.context`` answered the verify-done step with ``impl["test_inventory"]``,
the snapshot recorded at protection time (src/sofa/implement.py:852). A done
criterion naming a case collected after that snapshot was then judged against a
stale list. This case pins the promised contract: the verify-done context equals
``Worker.test_inventory(tree)`` and the collection holds no loader placeholder.
"""

import inspect
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker
from sofa.promote import Promoter


class VerifyDoneFreshInventoryTests(unittest.TestCase):
    """context(task, m, "verify-done", tree) answers with a fresh collection."""

    @staticmethod
    def _git(root, *args):
        subprocess.run(["git", "-C", str(root), *args], check=True,
                       capture_output=True)

    def _fixture_tree(self):
        root = Path(tempfile.mkdtemp(prefix="inventory-fresh-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        identity = ["-c", "user.name=sensor", "-c", "user.email=sensor@localhost"]
        self._git(root, "init", "-q")
        self._git(root, *identity, "commit", "--allow-empty", "-m", "base")
        tests = root / "tests"
        tests.mkdir()
        (tests / "__init__.py").write_text("", encoding="utf-8")
        (tests / "test_ok.py").write_text(
            "import unittest\n\n\nclass OkTests(unittest.TestCase):\n"
            "    def test_ok(self):\n        pass\n", encoding="utf-8")
        self._git(root, "add", "-A")
        self._git(root, *identity, "commit", "-m", "cases")
        return root

    def test_verify_done_context_answers_with_a_fresh_inventory(self):
        root = self._fixture_tree()
        # __init__ loads the profile, the estimate bands and the ledger handles; the context and test_inventory
        # surfaces read only the tree, so a bare instance keeps this sensor off the run configuration.
        worker = Worker.__new__(Worker)
        task = {"id": "sensor", "title": "sensor", "description": ""}
        ctx = worker.context(task, {"impl": {}}, "verify-done", root)
        fresh = worker.test_inventory(root)
        self.assertTrue(fresh, "fixture must collect at least one real case")
        self.assertFalse(
            any(row.startswith("unittest.loader._FailedTest.") for row in fresh),
            "every fixture module must import cleanly: " + repr(fresh))
        self.assertIn("tests.test_ok.OkTests.test_ok", fresh,
                      "the inventory must hold the fixture's real collected id: " + repr(fresh))
        self.assertEqual(
            ctx["test_inventory"], fresh,
            "verify-done must answer with the freshly collected inventory, "
            "not the cached impl snapshot")
        for key in ("baseline", "guard_proofs", "sources", "test_inventory_revision"):
            self.assertIn(key, ctx, "the verify-done context must carry " + key)
        self.assertEqual(
            ctx["test_inventory_revision"], worker.test_inventory_revision(root),
            "verify-done must answer with the freshly collected revision, not the cached impl snapshot")
        snippet = inspect.getsource(Worker.test_inventory)
        for token in ("top_level_dir='.'", "discover('tests', 'test_*.py'"):
            self.assertIn(token, snippet, "the collection snippet must stay unchanged: " + token)
        advance = inspect.getsource(Worker.advance)
        self.assertIn("inventory = self.test_inventory(tree)", advance,
                      "the failing-check routing must read a fresh inventory")
        self.assertNotIn('for c in impl.get("test_inventory")', advance,
                         "the failing-check routing must not read the cached snapshot")


class _RoutingWorker(Worker):
    """A Worker whose check-build inputs are supplied, so routing is observed instead of text-matched."""

    def __init__(self, tree, report, inventory, changed):
        self._tree, self._report, self._inventory, self._changed = tree, report, inventory, changed
        self.routed_to = []

    def tree_exists(self, m):
        return True

    def tree_of(self, m):
        return self._tree

    def run_checks(self, tree):
        return self._report

    def changed_test_modules(self, tree, base):
        return self._changed

    def test_inventory(self, tree):
        return self._inventory

    def correct(self, task, m, reason, *, nxt="implement"):
        self.routed_to.append(nxt)
        return nxt

    def repair_guard(self, task, m, reason, *, nxt="protect-tests"):
        self.routed_to.append(nxt)
        return nxt

    def project(self, task, m, nxt, *, parked=False):
        return nxt


class FailingCheckRoutingTests(unittest.TestCase):
    """A failing case in a changed test module routes to protect-tests on the fresh collection."""

    def test_routing_reads_a_fresh_inventory_not_the_cached_snapshot(self):
        report = {"passed": False,
                  "checks": [{"name": "unit", "passed": False, "exit": 1, "failures": ["test_bad"],
                              "diagnostics": ["AssertionError: boom"]}]}
        worker = _RoutingWorker(Path("/nonexistent"), report,
                                ["test_stale.StaleTests.test_bad"], {"test_stale"})
        task = {"id": "sensor", "title": "sensor", "description": "",
                "metadata": {"sofa": {"next_step": "check-build",
                                      # The protection-time snapshot predates the case failing now: routing
                                      # off this list would send the round to the implementer instead.
                                      "impl": {"tree": "/nonexistent", "base": "base-sha",
                                               "test_inventory": ["test_other.OtherTests.test_ok"]}}}}
        self.assertEqual(worker.advance(task), "protect-tests",
                         "a failing case in a changed test module belongs to protect-tests")
        self.assertEqual(worker.routed_to, ["protect-tests"])


class _ReviewContextCaptured(Exception):
    """Raised by the stub reviewer turn once the review context is captured."""


class _ReviewContextWorker(Promoter):
    """A Promoter whose first reviewer turn captures the prompt context, then stops."""

    def __init__(self, tree):
        self._tree = tree
        # perspectives() reads the risk and severity tables off the instance; this sensor
        # needs only the default perspectives, so empty tables keep it off the run config.
        self.risk, self.severity = {}, {}
        self.context = None

    def tree_of(self, m):
        return self._tree

    def diff_base(self, tree, base, head):
        return "base"

    def git(self, tree, *args):
        return "0" * 40 if "rev-parse" in args else ""

    def model_turn(self, task, step, context, **kwargs):
        self.context = context
        raise _ReviewContextCaptured()


class ReviewContextFreshInventoryTests(unittest.TestCase):
    """Sensor for c4: the reviewer context answers with a fresh collection.

    ``Promoter.review`` answered the reviewer prompt with the snapshot recorded at
    protection time. A case collected after that snapshot was then judged against a
    stale list. This case pins the promised contract: the review context equals
    ``Worker.test_inventory(tree)`` for the same tree and holds no loader
    placeholder.
    """

    @staticmethod
    def _git(root, *args):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)

    def _fixture_tree(self):
        root = Path(tempfile.mkdtemp(prefix="inventory-fresh-review-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        identity = ["-c", "user.name=sensor", "-c", "user.email=sensor@localhost"]
        self._git(root, "init", "-q")
        self._git(root, *identity, "commit", "--allow-empty", "-m", "base")
        tests = root / "tests"
        tests.mkdir()
        (tests / "__init__.py").write_text("", encoding="utf-8")
        (tests / "test_ok.py").write_text(
            "import unittest\n\n\nclass OkTests(unittest.TestCase):\n"
            "    def test_ok(self):\n        pass\n", encoding="utf-8")
        self._git(root, "add", "-A")
        self._git(root, *identity, "commit", "-m", "cases")
        return root

    def test_review_context_answers_with_a_fresh_collection_without_placeholders(self):
        tree = self._fixture_tree()
        # The protection-time snapshot: a loader placeholder plus a stale id. Forwarding
        # this list to the reviewers is the wrong change the guard names.
        cached = ["unittest.loader._FailedTest.stale", "tests.gone.GoneTests.test_gone"]
        task = {"id": "sensor", "title": "sensor", "description": ""}
        m = {"impl": {"tree": str(tree), "base": "base-sha", "test_inventory": cached}}
        worker = _ReviewContextWorker(tree)
        with self.assertRaises(_ReviewContextCaptured):
            worker.review(task, m)
        fresh = worker.test_inventory(tree)
        self.assertTrue(fresh, "fixture must collect at least one real case")
        self.assertFalse(
            any(row.startswith("unittest.loader._FailedTest.")
                for row in worker.context["test_inventory"]),
            "the reviewer context must not carry placeholder rows: "
            + repr(worker.context["test_inventory"]))
        self.assertEqual(
            worker.context["test_inventory"], fresh,
            "review must answer with the freshly collected inventory for the same tree, "
            "not the cached impl snapshot")
        self.assertEqual(
            worker.context["test_inventory_revision"], worker.test_inventory_revision(tree),
            "the revision beside the inventory must name the collection tree, "
            "not the cached impl snapshot revision")

    def test_review_context_keeps_an_empty_fresh_collection_over_cached_rows(self):
        tree = self._fixture_tree()
        # A collection that completes with zero cases must stay empty: falling back to the cached
        # snapshot would forward exactly the stale ids and placeholder rows the guard rejects.
        cached = ["unittest.loader._FailedTest.stale", "tests.gone.GoneTests.test_gone"]
        task = {"id": "sensor", "title": "sensor", "description": ""}
        m = {"impl": {"tree": str(tree), "base": "base-sha", "test_inventory": cached}}

        class _EmptyInventoryWorker(_ReviewContextWorker):
            def test_inventory(self, tree):
                return []

        worker = _EmptyInventoryWorker(tree)
        with self.assertRaises(_ReviewContextCaptured):
            worker.review(task, m)
        self.assertEqual(
            worker.context["test_inventory"], [],
            "a completed empty collection must be forwarded as-is, never the cached snapshot with "
            "placeholder rows: " + repr(worker.context["test_inventory"]))
