"""Regression sensors for sofa.citations.resolve (task sofa-d02256f4526d69293ee52dec051bc895).

Each case pins a documented contract item, never the current output of a
implementation that does not exist yet: the guards stay the sensors the
implement step is measured against.
"""

import os
import shutil
import tempfile
import unittest
from unittest import mock

from diwan import Refused
from sofa.citations import resolve
from sofa.planning import checked_output


def _make_tree(files):
    root = tempfile.mkdtemp(prefix="citations-guard-")
    for rel, content in files.items():
        path = os.path.join(root, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    return root


class AbsentPathCase(unittest.TestCase):
    def test_absent_path_refused_with_the_documented_message(self):
        tree = _make_tree({"f.py": "present_func()\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(
            resolve(tree, "see missing.py and f.py"),
            "cited path absent at base revision: missing.py",
        )
        self.assertEqual(resolve(tree, "see f.py"), "")
        self.assertTrue(resolve(tree, "missing.py:~740-741").startswith("cited path absent"))
        self.assertEqual(resolve(tree, "see /source/f.py:1"), "")
        self.assertEqual(resolve(tree, "see ./f.py"), "")
        self.assertEqual(resolve(tree, "/etc/passwd"),
                         "cited path absent at base revision: /etc/passwd")


class PastEofCase(unittest.TestCase):
    def test_range_past_eof_refused_and_in_range_accepted(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "f.py:9999").startswith("cited range past EOF: ")
        )
        self.assertTrue(
            resolve(tree, "f.py:30-9999").startswith("cited range past EOF: ")
        )
        self.assertEqual(resolve(tree, "f.py:1-3"), "")
        self.assertEqual(resolve(tree, "f.py:~1-3"), "")
        self.assertEqual(resolve(tree, "f.py:1-3:"), "")
        self.assertEqual(resolve(tree, "f.py:1-3: and more"), "")
        self.assertEqual(resolve(tree, "f.py:1,3"), "")
        self.assertTrue(resolve(tree, "f.py:1,9999").startswith("cited range past EOF: "))


class SymbolCase(unittest.TestCase):
    def test_module_symbol_citation_resolved_or_refused(self):
        tree = _make_tree(
            {"f.py": "def present_func():\n    return 1\n\npresent_const = 2\n"}
        )
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "f.py:absent_func").startswith(
                "cited symbol not defined: "
            )
        )
        self.assertTrue(
            resolve(tree, "f.py:absent_const").startswith(
                "cited symbol not defined: "
            )
        )
        self.assertEqual(resolve(tree, "f.py:present_func"), "")
        self.assertEqual(resolve(tree, "f.py:present_const"), "")


class TestCaseCase(unittest.TestCase):
    def test_test_citation_resolved_or_refused(self):
        tree = _make_tree(
            {
                "tests/x.py": (
                    "class PresentCase(unittest.TestCase):\n"
                    "    def test_ok(self):\n"
                    "        return None\n"
                )
            }
        )
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertTrue(
            resolve(tree, "tests/x.py:Missing.test_x", tests_only=True).startswith(
                "cited test case not found: "
            )
        )
        self.assertEqual(
            resolve(tree, "tests/x.py:PresentCase.test_ok", tests_only=True), ""
        )
        self.assertEqual(resolve(tree, "tests/x.py:PresentCase", tests_only=True), "")


class QuotedTokenCase(unittest.TestCase):
    def test_wrapped_citation_tokens_are_trimmed_not_refused(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, "`f.py:1-3"), "")
        self.assertEqual(resolve(tree, "`f.py:1-3`"), "")
        self.assertEqual(resolve(tree, "(f.py:1-3)"), "")
        self.assertEqual(resolve(tree, "[f.py:1-3]"), "")
        self.assertEqual(resolve(tree, "see `f.py:1-3` in the answer"), "")


class FirstRefusalCase(unittest.TestCase):
    def test_first_bad_token_decides_the_refusal(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        refusal = resolve(tree, "f.py:9999 missing.py")
        self.assertTrue(refusal.startswith("cited range past EOF: "))


class UnsafeAndBoundsCase(unittest.TestCase):
    def test_unsafe_paths_and_bad_bounds_are_refused(self):
        tree = _make_tree({"f.py": "a\nb\nc\n", "sub/keep.txt": "x\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        for token in ("/etc/passwd", "sub/../../f.py", "x/.git/config"):
            self.assertEqual(
                resolve(tree, token),
                "cited path absent at base revision: " + token,
            )
        self.assertEqual(
            resolve(tree, "f.py:0"), "cited range past EOF: f.py:0"
        )
        self.assertEqual(
            resolve(tree, "f.py:3-1"), "cited range past EOF: f.py:3-1"
        )


class DoubleColonCase(unittest.TestCase):
    def test_double_colon_symbol_citation_resolves(self):
        tree = _make_tree({"f.py": "def present_func():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, "f.py::present_func"), "")
        self.assertTrue(
            resolve(tree, "f.py::absent_func").startswith(
                "cited symbol not defined: "
            )
        )


class UnparseableSourceCase(unittest.TestCase):
    def test_pathological_source_is_a_skip_not_a_raise(self):
        deep = "(" * 5000 + "1" + ")" * 5000 + "\n"
        tree = _make_tree({"deep.py": deep})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertIsInstance(resolve(tree, "deep.py:TABLE"), str)


class ExemptAndLimitCase(unittest.TestCase):
    def test_sofa_paths_and_slashless_tokens_are_untouched(self):
        tree = _make_tree({})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, ".sofa/issues/42"), "")
        self.assertEqual(resolve(tree, ".sofa/history/x"), "")
        self.assertEqual(resolve(tree, ".sofa/attachments/a"), "")
        self.assertEqual(resolve(tree, "private/operator.json"), "")
        self.assertEqual(resolve(tree, "README"), "")


class ProseSlashTokenCase(unittest.TestCase):
    def test_relative_prose_word_pairs_and_existing_dirs_are_not_citations(self):
        tree = _make_tree({"src/sofa/x.py": "a\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        for text in ("use try/except here", "abandon/pop is returned", "controller/log output",
                     "ValueError/OSError/yaml.YAMLError is caught here",
                     "see src/", "touch src/sofa/",
                     "GET /api/control returns the panel", "POST /api/snapshot refresh"):
            with self.subTest(text=text):
                self.assertEqual(resolve(tree, text), "")

    def test_real_unsafe_and_dotted_paths_still_refuse(self):
        tree = _make_tree({"src/sofa/x.py": "a\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        for token in ("/etc/passwd", "x/.git/config", "src/absent.py"):
            with self.subTest(token=token):
                self.assertEqual(resolve(tree, token), "cited path absent at base revision: " + token)

    def test_negated_absent_paths_are_not_citations(self):
        tree = _make_tree({"src/sofa/x.py": "a\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(
            resolve(tree, "Chosen approach: no new memories-ADRs.md; no docs/adr/ directory instead."), "")
        self.assertEqual(
            resolve(tree, "Do not create a new memories-ADRs.md or docs/adr/ directory."), "")
        self.assertEqual(
            resolve(tree, "see memories-ADRs.md"),
            "cited path absent at base revision: memories-ADRs.md")

    def test_existing_directories_and_unique_basenames_resolve(self):
        tree = _make_tree({"src/sofa/sub/x.py": "a\nb\n", "tests/sofa/test_x.py": "a\nb\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, "edit src/sofa"), "")
        self.assertEqual(resolve(tree, "see test_x.py:1-2"), "")
        self.assertTrue(resolve(tree, "see test_x.py:9999").startswith("cited range past EOF: "))
        self.assertEqual(resolve(tree, "at 6e345a26a901f31f84bea996d140a076e7d4dd66:tests/sofa/test_x.py:1"), "")
        self.assertEqual(resolve(tree, "add src/new_module.py:1-5"), "")
        self.assertEqual(resolve(tree, "glob test_*.py and template .sofa/memory/<key>.md and w.decode('utf-8')"), "")
        ambiguous = _make_tree({"a/dup.py": "x\n", "b/dup.py": "y\n",
                                "config/a/SKILL.md": "x\n", "config/b/SKILL.md": "y\n"})
        self.addCleanup(shutil.rmtree, ambiguous, True)
        # An ambiguous shared basename names a file kind, not one path claim; a unique bare
        # filename still resolves and a missing one still refuses.
        self.assertEqual(resolve(ambiguous, "see dup.py"), "")
        self.assertEqual(resolve(ambiguous, "mention SKILL.md and .py"), "")
        self.assertEqual(resolve(ambiguous, "see absent.py"),
                         "cited path absent at base revision: absent.py")
        memory = _make_tree({".sofa/memory/design-decisions.md": "x\n",
                             "config/skills/process/verify-done/SKILL.md": "\n".join(
                                 f"line {i}" for i in range(1, 65))})
        self.addCleanup(shutil.rmtree, memory, True)
        self.assertEqual(resolve(memory, "see design-decisions.md"), "")
        self.assertEqual(resolve(memory, "verify-done/SKILL.md:41-50"), "")
        self.assertEqual(resolve(memory, "other/absent.md"), "cited path absent at base revision: other/absent.md")
        self.assertEqual(resolve(memory, "add tests/sofa/test_new_guard.py"), "")
        self.assertEqual(resolve(memory, "create .sofa/memory/new-note.md"), "")
        self.assertEqual(resolve(memory, "see docs/adr/NNNN.md for example"), "")
        old_layout = _make_tree({"config/process/process.mvp.yaml": "x\n"})
        self.addCleanup(shutil.rmtree, old_layout, True)
        self.assertEqual(resolve(old_layout, "Project Configuration/process.mvp.yaml"), "")


class NullBytePathCase(unittest.TestCase):
    def test_unencodable_path_is_refused_not_raised(self):
        tree = _make_tree({"f.py": "a\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(
            resolve(tree, "f\x00.py"),
            "cited path absent at base revision: f\x00.py",
        )


class LazyReadCase(unittest.TestCase):
    def test_bare_path_token_does_not_read_file_content(self):
        tree = _make_tree({"f.py": "a\nb\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with mock.patch(
            "sofa.citations._read_text",
            side_effect=AssertionError("bare path token read content"),
        ):
            self.assertEqual(resolve(tree, "see f.py today"), "")
        self.assertEqual(resolve(tree, "f.py:1-2"), "")


class StrictReadFailureCase(unittest.TestCase):
    """C2: in strict mode a read failure is a refusal, not a skip; default stays a skip."""

    def test_read_failure_refuses_in_strict_mode(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with mock.patch("sofa.citations._read_text", return_value=None):
            refusal = resolve(tree, "f.py:1-3", strict=True)
        self.assertTrue(
            refusal.startswith("cited source unreadable at base revision: "),
            refusal,
        )
        with mock.patch("sofa.citations._read_text", return_value=None):
            self.assertEqual(resolve(tree, "f.py:1-3"), "")


class StrictUnparseableCase(unittest.TestCase):
    """C3: in strict mode an unparseable source refuses instead of skipping."""

    def test_pathological_source_refuses_in_strict_mode(self):
        deep = "(" * 5000 + "1" + ")" * 5000 + "\n"
        tree = _make_tree({"deep.py": deep})
        self.addCleanup(shutil.rmtree, tree, True)
        refusal = resolve(tree, "deep.py:TABLE", strict=True)
        self.assertTrue(
            refusal.startswith("cited source unparseable at base revision: "),
            refusal,
        )
        # Pin the default branch on the same input: a change that refuses
        # unconditionally, or that ignores ``strict``, leaves the assertion
        # above green and would pass this guard while breaking every
        # non-strict caller that relies on the documented skip.
        self.assertEqual(resolve(tree, "deep.py:TABLE"), "")


class StrictVerifiedCase(unittest.TestCase):
    """C4: strict must not refuse a checkable citation; a verified range is accepted."""

    def test_readable_range_accepts_empty_in_strict_mode(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        self.assertEqual(resolve(tree, "f.py:1-3", strict=True), "")


class StrictRangeUnreadableCase(unittest.TestCase):
    """C2: the _check_range MemoryError branch skips by default and refuses in strict mode.

    Without this case the strict wiring inside _check_range is unobserved: a
    change that refuses unconditionally, or that drops ``strict`` on that path,
    stays green on the read-failure case alone.
    """

    class _Unsplittable(str):
        """A readable source whose line counting raises MemoryError."""

        def splitlines(self, *args, **kwargs):
            raise MemoryError

    def test_range_that_cannot_be_counted_refuses_in_strict_mode(self):
        tree = _make_tree({"f.py": "a\nb\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        source = self._Unsplittable("a\nb\n")
        with mock.patch("sofa.citations._read_text", return_value=source):
            refusal = resolve(tree, "f.py:1-2", strict=True)
        self.assertTrue(
            refusal.startswith("cited source unreadable at base revision: "),
            refusal,
        )
        with mock.patch("sofa.citations._read_text", return_value=source):
            self.assertEqual(resolve(tree, "f.py:1-2"), "")


class DocstringStrictCase(unittest.TestCase):
    """C7: docstrings name the strict switch and which skips become refusals."""

    def test_docstrings_name_strict_and_the_refusing_skips(self):
        import sofa.citations as citations_module

        module_doc = citations_module.__doc__ or ""
        self.assertIn("``strict=True`` turns the skips", module_doc)
        self.assertIn("an unreadable source and an unparseable one", module_doc)
        self.assertIn("an unreadable file is a skip,", module_doc)
        resolve_doc = resolve.__doc__ or ""
        self.assertIn(
            "``strict`` decides what a check that cannot be made means", resolve_doc
        )
        self.assertIn(
            "unreadable or unparseable source is a skip; in strict mode it is a refusal",
            resolve_doc,
        )


class NoGateSymbolCase(unittest.TestCase):
    """C8: the change stays in the scanner; no citation_gate symbol here."""

    def test_no_citation_gate_symbol_is_introduced(self):
        import sofa.citations as citations_module

        self.assertFalse(hasattr(citations_module, "citation_gate"))
        self.assertTrue(callable(citations_module.resolve))


class ReadFailureCase(unittest.TestCase):
    def test_read_failure_degrades_to_skip(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with mock.patch("sofa.citations._read_text", return_value=None):
            self.assertEqual(resolve(tree, "f.py:1-3"), "")


class OversizedRangeCase(unittest.TestCase):
    def test_over_limit_digit_range_is_refused_not_raised(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        digits = "9" * 5000
        self.assertEqual(
            resolve(tree, "f.py:" + digits),
            "cited range past EOF: f.py:" + digits,
        )
        self.assertEqual(
            resolve(tree, "f.py:" + digits + "-1"),
            "cited range past EOF: f.py:" + digits + "-1",
        )


def _plannable_assessment():
    """The minimal assessment plannable() accepts, so the gate branches run."""
    return {
        "disposition": "assessed",
        "cost_band": "s",
        "change_risk": "low",
        "priority": "normal",
        "severity": "major",
    }


def _pin(step):
    return {"step": step, "policy": {}}


class GateWiringCase(unittest.TestCase):
    """Criterion C5: the define-done gate refuses a design citing a path absent at
    base when a tree is bound, and accepts the same output unchanged with tree=None."""

    def test_define_done_bad_citation_refused_with_tree_and_accepted_without_tree(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        item = {"id": "i", "metadata": {"sofa": {"assessment": _plannable_assessment()}}}
        output = {
            "design": "the edit touches missing.py and keeps f.py behaviour",
            "criteria": [
                {"id": "C1", "kind": "executable", "check": "run the suite",
                 "expected": "exit 0", "artifact": "f.py"},
            ],
        }
        with self.assertRaises(Refused) as refused:
            checked_output(_pin("define-done"), item, dict(output), {}, tree=tree)
        self.assertEqual(str(refused.exception), resolve(tree, output["design"]))
        accepted = checked_output(_pin("define-done"), item, dict(output), {}, tree=None)
        self.assertEqual(accepted["design"], output["design"])


class TouchpointCase(unittest.TestCase):
    """Criterion C6: a plan task touchpoint absent at base is refused with the
    resolve message before the plan store, and tree=None plans unchanged."""

    def test_plan_task_touchpoint_absent_at_base_refused_and_untouched_without_tree(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        item = {"id": "i", "metadata": {"sofa": {
            "assessment": _plannable_assessment(),
            "done_criteria": [
                {"id": "C1", "kind": "executable", "check": "run the suite",
                 "expected": "exit 0", "artifact": "f.py"},
            ],
        }}}
        output = {"tasks": [{
            "key": "t1", "title": "T", "description": "D", "criteria": ["C1"],
            "depends_on": [], "touchpoints": ["src/missing.py"],
        }]}
        with self.assertRaises(Refused) as refused:
            checked_output(_pin("plan-tasks"), item, dict(output), {}, tree=tree)
        self.assertEqual(str(refused.exception), resolve(tree, "src/missing.py"))
        accepted = checked_output(_pin("plan-tasks"), item, dict(output), {}, tree=None)
        self.assertEqual(accepted["tasks"], output["tasks"])


class PinBoundSnapshotCase(unittest.TestCase):
    """The production caller builds the pin before calling checked_output, so a snapshot bound on the pin
    arms the same four-argument call it already makes: no call site signature change is needed for a design
    citing a path absent at base to be refused."""

    def test_pin_bound_snapshot_arms_the_gate_for_a_four_argument_caller(self):
        tree = _make_tree({"f.py": "a\nb\nc\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        item = {"id": "i", "metadata": {"sofa": {"assessment": _plannable_assessment()}}}
        output = {
            "design": "the edit touches missing.py and keeps f.py behaviour",
            "criteria": [
                {"id": "C1", "kind": "executable", "check": "run the suite",
                 "expected": "exit 0", "artifact": "f.py"},
            ],
        }
        pin = {"step": "define-done", "policy": {}, "tree": tree}
        with self.assertRaises(Refused) as refused:
            checked_output(pin, item, dict(output), {})
        self.assertEqual(str(refused.exception), resolve(tree, output["design"]))


if __name__ == "__main__":
    unittest.main()
