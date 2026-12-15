"""Regression guards: cited file bodies attached in step context.

Task sofa-40e50451b49871f9f47fcadeafe27642. Red-until-implement acceptance
tests: the citation extractor does not exist yet, so the citation cases fail
on this tree and must pass once src/sofa/implement.py attaches cited bodies
in Worker.sources/Worker.context. Assertions pin the done criteria
(C1-C4, C8), never the behaviour the code produces now. The skip case is
green before and after and pins the missing/symlink/non-UTF8 skip contract
against its declared mutation.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker


class CriterionCitationTests(unittest.TestCase):
    """Worker.context for verify-done must attach cited file bodies."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.tree = root / "tree"
        self.sofa = self.tree / "src" / "sofa"
        self.sofa.mkdir(parents=True)
        (self.sofa / "decisions.py").write_text(
            "def open_decision(store, key):\n    return store.recall(key)\n\n\n"
            "def decide(item, verdict):\n    item['verdict'] = verdict\n", encoding="utf-8")
        (self.sofa / "report.py").write_text(
            "def render(item):\n    return item\n", encoding="utf-8")
        (self.sofa / "controller.py").write_text(
            "def tick(worker):\n    worker.advance()\n", encoding="utf-8")
        self._git("init")
        self._git("config", "user.email", "fixture@example.invalid")
        self._git("config", "user.name", "Fixture")
        self._git("add", "-A")
        self._git("commit", "-m", "fixture")
        self.worker = Worker.__new__(Worker)

    def _git(self, *args):
        subprocess.run(["git", "-C", str(self.tree), *args], check=True,
                       capture_output=True, text=True)

    @staticmethod
    def _criteria(*artifacts):
        return [{"id": "C%d" % number, "artifact": artifact,
                 "check": "documented contract", "expected": "documented contract"}
                for number, artifact in enumerate(artifacts, 1)]

    def _context(self, criteria, touchpoints=("tests/sofa/test_implement_sources.py",)):
        meta = {"done_criteria": list(criteria), "touchpoints": list(touchpoints)}
        task = {"id": "sofa-fixture", "title": "fixture", "description": "fixture"}
        return self.worker.context(task, meta, "verify-done", self.tree)

    def test_cited_file_without_matching_touchpoint_is_attached(self):
        # C1: artifact cites src/sofa/decisions.py:27-37; no touchpoint matches.
        context = self._context(self._criteria("src/sofa/decisions.py:27-37"))
        self.assertIn("src/sofa/decisions.py", context["sources"])
        self.assertIn("def open_decision", context["sources"]["src/sofa/decisions.py"])

    def test_citation_line_suffix_is_stripped_from_the_source_key(self):
        # C2: 'src/sofa/report.py:156' resolves to the key 'src/sofa/report.py'.
        context = self._context(self._criteria("src/sofa/report.py:156"))
        self.assertIn("src/sofa/report.py", context["sources"])
        self.assertNotIn("src/sofa/report.py:156", context["sources"])
        self.assertIn("def render", context["sources"]["src/sofa/report.py"])

    def test_cited_body_is_bounded_at_200_000_characters(self):
        # C3: a cited body longer than 200_000 characters attaches cut to 200_000.
        (self.sofa / "big.py").write_text("x = 1\n" * 50_000, encoding="utf-8")
        context = self._context(self._criteria("src/sofa/big.py"))
        body = context["sources"].get("src/sofa/big.py")
        self.assertIsNotNone(body, "cited body src/sofa/big.py not attached")
        self.assertEqual(len(body), 200_000)
        self.assertTrue(body.startswith("x = 1\n"))

    def test_unreadable_and_missing_citations_are_skipped_silently(self):
        # C4: missing, symlinked and non-UTF8 citations stay absent; no exception.
        (self.sofa / "binary.py").write_bytes(b"\xff\xfe\x00 binary")
        (self.sofa / "link.py").symlink_to(self.sofa / "report.py")
        skipped = self._criteria("src/sofa/missing.py", "src/sofa/link.py",
                                 "src/sofa/binary.py")
        context = self._context(skipped, touchpoints=["src/sofa/link.py"])
        for path in ("src/sofa/missing.py", "src/sofa/link.py", "src/sofa/binary.py"):
            self.assertNotIn(path, context["sources"])

    def test_the_four_retro_citations_attach_within_bounds(self):
        # C8: report.py:156, controller.py:161 and decisions open_decision/decide
        # attach; the total stays inside the 40-path, 200_000-char bound.
        context = self._context(self._criteria(
            "src/sofa/report.py:156", "src/sofa/controller.py:161",
            "src/sofa/decisions.py:27-37", "src/sofa/decisions.py:40-52"))
        for path in ("src/sofa/report.py", "src/sofa/controller.py", "src/sofa/decisions.py"):
            self.assertIn(path, context["sources"])
        self.assertIn("def open_decision", context["sources"]["src/sofa/decisions.py"])
        self.assertIn("def decide", context["sources"]["src/sofa/decisions.py"])
        self.assertLessEqual(sum(map(len, context["sources"].values())), 40 * 200_000)

    def test_citation_gaps_names_absent_citations_for_promised_steps(self):
        # C7: citation_gaps names every cited path absent from the tree with the
        # documented message, never a present citation, and context() exposes it
        # as ctx['citation_gaps'] for protect-tests, implement and verify-done.
        # Red until implement adds Worker.citation_gaps and the wiring.
        (self.sofa / "binary.py").write_bytes(b"\xff\xfe\x00 binary")
        (self.sofa / "link.py").symlink_to(self.sofa / "report.py")
        cited = ("src/sofa/missing.py", "src/sofa/link.py", "src/sofa/binary.py")
        expected = {path: "cited but absent at base revision" for path in cited}
        for step in ("protect-tests", "implement", "verify-done"):
            meta = {"done_criteria": self._criteria(
                "src/sofa/missing.py", "src/sofa/link.py",
                "src/sofa/binary.py", "src/sofa/report.py"),
                "touchpoints": ["tests/sofa/test_implement_sources.py"]}
            task = {"id": "sofa-fixture", "title": "fixture", "description": "fixture"}
            context = self.worker.context(task, meta, step, self.tree)
            self.assertEqual(context.get("citation_gaps"), expected,
                             "ctx['citation_gaps'] wrong for step " + step)
            self.assertIn("src/sofa/report.py", context["sources"])
            self.assertNotIn("src/sofa/report.py", context.get("citation_gaps", {}))

    def test_citation_set_is_capped_at_40_paths(self):
        # 48 real cited files exist; the capped context keeps at most 40 paths.
        for index in range(45):
            pad = self.sofa / ("pad%02d.py" % index)
            pad.write_text("# pad %d\n" % index, encoding="utf-8")
        artifacts = ["src/sofa/pad%02d.py" % index for index in range(45)]
        context = self._context(self._criteria(*artifacts))
        self.assertLessEqual(len(context["sources"]), 40)
