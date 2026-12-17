"""Regression sensor for the implement step's test inventory builder.

Criterion c2: under a runner-like environment (no PYTHONPATH in the parent, no
``src`` directory on sys.path), the builder at ``src/sofa/implement.py:667-686``
(``Worker.test_inventory``) must collect the real suite by itself: zero rows
starting ``unittest.loader._FailedTest.`` and ``tests.sofa.test_implement``
among the collected ids. A builder that silently degrades to loader-error
placeholders makes every downstream "is this case registered" judgement
meaningless, so this module pins the contract instead of the current output.
"""

import importlib
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FAILED_PLACEHOLDER = "unittest.loader._FailedTest."

# The reference collection: the discover call the builder is expected to make,
# run by this test itself, so a builder that returns a different inventory is
# caught here and not only in some other module's assertion.
REFERENCE = """import unittest
def ids(s):
    for t in s:
        yield from (ids(t) if isinstance(t, unittest.TestSuite) else [t.id()])
print('\\n'.join(ids(unittest.defaultTestLoader.discover(
    'tests', 'test_*.py', top_level_dir='.'))))"""


def _worker():
    """Import the builder inside the case, never at module import.

    A mutation of ``src/sofa/implement.py`` may break that module's import (a
    renamed name, a broken statement, a removed definition). A module-scope
    ``from sofa.implement import Worker`` would then turn this whole module into
    a ``unittest.loader._FailedTest`` placeholder, whose id carries the module
    and not a case name, so the mutation proof reports "the suite failed, but
    not on the guard's own case" and the guard's own red run is never
    attributed. Importing here keeps a broken builder a failure of the case that
    owns it; a working builder on a mutated one is reached the same way.
    """
    src = str(ROOT / "src")
    added = src not in (os.path.abspath(entry or ".") for entry in sys.path)
    if added:
        sys.path.insert(0, src)
    try:
        # ``test_inventory`` reads only the tree path, so it is taken off the class: ``Worker.__init__``
        # needs eleven collaborators that have nothing to do with discovery, and constructing one here made
        # this sensor red on every revision for the wrong reason (TypeError, recorded as an ERROR, which the
        # mutation proof cannot credit to this case).
        return importlib.import_module("sofa.implement").Worker.test_inventory
    finally:
        # Leave sys.path as it was found: the module object stays cached, and a leaked src entry would
        # change how every later case in this same process imports sofa.
        if added and src in sys.path:
            sys.path.remove(src)


class InventoryParitySensor(unittest.TestCase):
    """The inventory builder must self-sufficiently collect the whole suite."""

    def setUp(self):
        # Runner-like environment: the caller supplies no PYTHONPATH and no src
        # on sys.path, so any success must come from the builder's own injection
        # at src/sofa/implement.py:667-686, not from the harness leaking it in.
        self._saved_env = os.environ.get("PYTHONPATH")
        self._saved_path = list(sys.path)
        os.environ.pop("PYTHONPATH", None)
        src = str(ROOT / "src")
        sys.path[:] = [entry for entry in sys.path
                       if os.path.abspath(entry or ".") != os.path.abspath(src)]
        self.addCleanup(self._restore)

    def _restore(self):
        if self._saved_env is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = self._saved_env
        sys.path[:] = self._saved_path

    def _reference(self):
        """The inventory an independent collection of this same tree produces.

        The builder is not trusted to describe its own success: a change that
        drops rows, or that keeps the placeholder list empty while collecting a
        different tree, must fail this case rather than some other module's. The
        collection runs in a subprocess, so neither this process's sys.path nor
        its PYTHONPATH can make a builder that injects nothing look correct.
        """
        env = dict(os.environ)
        # The reference collection must import the tree's own package: name the path here instead of a
        # module-level name that does not exist (F821 at this line was the previous round's only failure).
        env["PYTHONPATH"] = str(ROOT / "src")
        try:
            proc = subprocess.run([sys.executable, "-c", REFERENCE], cwd=ROOT, capture_output=True,
                                  text=True, errors="replace", timeout=120, env=env)
        except subprocess.TimeoutExpired:
            # A slow or wedged reference collection fails as this case's own assertion: unittest records an
            # uncaught TimeoutExpired as an ERROR, and the mutation proof credits only a case in the FAIL rows.
            self.fail("the reference collection timed out after 120s")
        if proc.returncode != 0:
            self.fail("the reference collection failed (exit %s): %s"
                      % (proc.returncode, (proc.stderr or "").strip()[:300]))
        return {line.strip() for line in proc.stdout.splitlines() if line.strip()}

    def _rows(self):
        """The builder's rows, or this case's own assertion failure.

        A wrong change to the builder can make ``sofa.implement`` raise on import, or the builder raise
        while it runs; unittest records that as an ERROR, and a mutation proof only credits the case it
        names among the FAIL rows. Turning every such raise into ``self.fail`` keeps the red run
        attributed to this sensor instead of to the loader-error placeholders a broken import creates
        elsewhere in the suite.
        """
        try:
            rows = _worker()(None, ROOT)
        except Exception as exc:  # a broken builder is a failed guard, never an errored case
            self.fail("the builder raised %s: %s" % (type(exc).__name__, exc))
        self.assertIsInstance(rows, list, "the builder must return a list of case-id strings")
        # Check the row shape here, before any caller calls a string method on a row. A builder mutation
        # that returns objects instead of case-id strings must fail THIS case as an AssertionError: an
        # AttributeError raised inside a test is recorded as an ERROR, and a mutation proof that matches only
        # FAIL rows then reports "the suite failed, but not on the guard's own case", so the guard's own red
        # run is never attributed to it.
        bad = [row for row in rows if not isinstance(row, str)]
        if bad:
            self.fail("inventory rows must be plain case-id strings, not objects: " + repr(bad[0])[:80])
        return rows

    def test_builder_collects_the_real_suite_under_a_runner_like_env(self):
        rows = self._rows()
        self.assertTrue(rows, "the builder returned no inventory at all")
        placeholders = [row for row in rows if row.startswith(FAILED_PLACEHOLDER)]
        self.assertEqual(
            placeholders, [],
            "the builder degraded to loader-error placeholders under a "
            "runner-like env: " + ", ".join(placeholders[:5]))
        # The builder returns collected case ids, not module names, so a module is
        # present when some row is its id or starts with it (module.Class.method).
        # An exact-equality check here made the sensor red for the wrong reason.
        # Every module listed is real and collected at the revision this sensor was
        # written against: a builder whose return drops collected rows (any of
        # them) must fail this case in-process, on its own assertion, not merely
        # somewhere in its discovery subprocess where a proof run's parent env can
        # mask the effect.
        required = ["tests.sofa.test_implement", "tests.sofa.test_implement_sources",
                    "tests.sofa.test_checks", "tests.ottoman.test_store"]
        for module in required:
            collected = [row for row in rows if row == module or row.startswith(module + ".")]
            self.assertTrue(
                collected,
                "the builder must collect %s; the suite it returned held %s rows"
                % (module, len(rows)))
        # Parity, and the reason this module is named after it: the builder is not
        # trusted to describe its own success. A change that drops a row, or that
        # returns rows from a different tree, must fail this case on its own
        # assertion; a proof run otherwise reports "the suite failed, but not on
        # the guard's own case" and the red run is never attributed here.
        self.assertNotIn("PYTHONPATH", os.environ)
        reference = self._reference()
        self.assertTrue(reference, "the reference collection returned no inventory")
        gathered = set(rows)
        extra = sorted(gathered - reference)
        dropped = sorted(reference - gathered)
        self.assertEqual(extra, [], "the builder returned rows no collection of this tree has: "
                                    + ", ".join(extra[:5]))
        self.assertEqual(dropped, [], "the builder dropped collected rows: " + ", ".join(dropped[:5]))

    def test_row_shape_is_plain_strings_not_row_objects(self):
        rows = self._rows()
        self.assertTrue(rows, "the builder returned no inventory at all")
        for row in rows:
            self.assertIsInstance(
                row, str,
                "inventory rows must be plain case-id strings, not objects: "
                + repr(row)[:80])
        self.assertTrue(
            all(row.startswith(FAILED_PLACEHOLDER) is False for row in rows),
            "placeholder rows must not be reported as collected cases")


if __name__ == "__main__":
    unittest.main()
