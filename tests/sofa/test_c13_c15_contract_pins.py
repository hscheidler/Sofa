"""Executable pins for the contract criteria C13 and C15.

C15 promises the change adds no public method to ``sofa.storage.Store``. The
regression files named by C13 pin behaviour, not that surface, so a new public
method would pass them. This pin records the surface itself: the public names of
dir(Store), so a new public member of any kind — plain function, classmethod,
staticmethod or property — fails the pin. C13 also names the four files that must
stay in the suite, so their presence is pinned here too.
"""
import unittest
from pathlib import Path

from sofa.storage import Store

TESTS = Path(__file__).resolve().parent

# C13: the regression files this change must keep green.
C13_FILES = (
    "test_storage.py",
    "test_controller_tick.py",
    "test_controller_deferrals.py",
    "test_controller_ledger_gate.py",
)

# C15: Store's public surface on the candidate revision; the change adds none.
# Improvement observations deliberately extend the memory surface with memory_put and forget_memory.
PUBLIC_METHODS = (
    "append_notes", "claim_next", "claim_ready", "claim_ready_from", "close",
    "create", "forget_memory", "gates_for", "history", "issue", "link", "links", "list",
    "manual_gate", "memory", "memory_keys", "memory_linked", "memory_put", "project_step",
    "ready", "ready_from",
            "ready_ordered", "recall", "records", "release", "remember",
    "removal_available", "reopen", "resolve_gate", "step_ready", "unlink", "update",
)


class StoreSurfacePin(unittest.TestCase):
    def test_store_gains_no_public_method(self):
        # dir() reads every public member regardless of kind: a public classmethod
        # or property is invisible to inspect.isfunction, so the pin reads the full
        # public namespace instead of the function subset (findings 3cd889d0, c0e1fde1).
        names = [name for name in dir(Store) if not name.startswith("_")]
        self.assertEqual(tuple(sorted(names)), tuple(sorted(PUBLIC_METHODS)))


class RegressionFilesPresent(unittest.TestCase):
    def test_the_c13_regression_files_are_in_the_suite(self):
        for name in C13_FILES:
            with self.subTest(name=name):
                self.assertTrue((TESTS / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
