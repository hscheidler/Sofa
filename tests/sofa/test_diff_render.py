"""Acceptance sensors for the numbered diff renderer (done criteria C1-C7).

src/sofa/diff.py is created by the implementation step and must satisfy these
cases unmodified; they are the pre-implementation sensors for the task.
Carries C1 byte-exact numbering, C2 12-line context window at head, C3
head-number citation for an added line, C6 elide/truncate/binary/empty
degradation, and C7 control stripping with tab preserved and --no-color
honoured.
"""

import inspect
import re
import tempfile
import unittest
from pathlib import Path

from sofa import candidate_checks
from sofa import delivery, implement, promote
from sofa.diff import (DIFF_CHAR_LIMIT, DIFF_CONTEXT_LINES, _bounded, _diff_name,
                        number_diff, render_diff)

SAMPLE_DIFF = (
    "diff --git a/f.txt b/f.txt\n"
    "index 1111111..2222222 100644\n"
    "--- a/f.txt\n"
    "+++ b/f.txt\n"
    "@@ -1,2 +1,2 @@\n"
    "-old\n"
    "+new\n"
    " keep\n"
)

CONTROL_DIFF = (
    "diff --git a/c.txt b/c.txt\n"
    "--- a/c.txt\n"
    "+++ b/c.txt\n"
    "@@ -1,2 +1,2 @@\n"
    "-x\ry\n"
    "+a\tb\x1b[31m\n"
    " n\x00ul\x07\n"
)


class Repo:
    """Minimal git fixture driven only through candidate_checks.git."""

    def __init__(self, files):
        self.dir = tempfile.mkdtemp(prefix="sofa-diff-fixture-")
        for argv in (("init", "--quiet", "."),
                     ("config", "user.email", "sofa@example.invalid"),
                     ("config", "user.name", "Sofa Diff Tests")):
            candidate_checks.git(self.dir, *argv)
        self.base = self.commit(files)

    def _write(self, files):
        for name, payload in files.items():
            path = Path(self.dir) / name
            if isinstance(payload, bytes):
                path.write_bytes(payload)
            else:
                path.write_text("".join(line + "\n" for line in payload),
                                encoding="utf-8")

    def commit(self, files):
        self._write(files)
        candidate_checks.git(self.dir, "add", "--all")
        candidate_checks.git(self.dir, "commit", "--quiet", "--allow-empty",
                             "-m", "c")
        return candidate_checks.git(self.dir, "rev-parse", "HEAD")


class C1Tests(unittest.TestCase):
    """C1: number_diff reproduces the byte-exact numbered fixture."""

    def test_c1_number_diff_is_byte_exact(self):
        self.assertEqual(
            number_diff(SAMPLE_DIFF),
            "diff --git a/f.txt b/f.txt\n"
            "index 1111111..2222222 100644\n"
            "--- a/f.txt\n"
            "+++ b/f.txt\n"
            "@@ -1,2 +1,2 @@\n"
            "      |-old\n"
            "     1|+new\n"
            "     2| keep\n",
        )


class C2Tests(unittest.TestCase):
    """C2: change at head line 50 of a 100-line file, context 12."""

    @classmethod
    def setUpClass(cls):
        base = ["line %d" % n for n in range(1, 101)]
        head = list(base)
        head[49] = "line 50 changed"
        cls.repo = Repo({"f.txt": base})
        cls.head = cls.repo.commit({"f.txt": head})

    def test_c2_context_window_at_head(self):
        self.assertEqual(DIFF_CONTEXT_LINES, 12)
        out = render_diff(self.repo.dir, self.repo.base, self.head,
                          context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)
        self.assertIn("    50|+line 50 changed\n", out)
        self.assertIn("      |-line 50\n", out)
        for number in range(38, 63):
            if number != 50:
                self.assertIn("%6d| line %d\n" % (number, number), out)
        self.assertNotIn("line 37\n", out)
        self.assertNotIn("line 63\n", out)
        numbered = re.findall(r"(?m)^\s*\d+\| ", out)
        self.assertEqual(len(numbered), 24, out)


class C3Tests(unittest.TestCase):
    """C3: an added line cites the head number parsed from the hunk."""

    def test_c3_added_line_carries_head_number(self):
        repo = Repo({"f.txt": ["a", "c"]})
        head = repo.commit({"f.txt": ["a", "b", "c"]})
        out = render_diff(repo.dir, repo.base, head, context=12,
                          limit=DIFF_CHAR_LIMIT)
        self.assertIn("     1| a\n", out)
        self.assertIn("     2|+b\n", out)
        self.assertIn("     3| c\n", out)


class C6Tests(unittest.TestCase):
    """C6: bounded degrade over limit, binary-only and empty diffs."""

    def test_c6_elide_truncate_binary_empty(self):
        base = {
            "a_small.txt": ["keep", "small", "tail"],
            "b_mid.txt": ["mid %d" % n for n in range(1, 41)],
            "c_big.txt": ["big %d" % n for n in range(1, 101)],
        }
        mid = list(base["b_mid.txt"])
        mid[4] = "mid 5 changed"
        mid[19] = "mid 20 changed"
        mid[34] = "mid 35 changed"
        big = list(base["c_big.txt"])
        for number in range(10, 101, 10):
            big[number - 1] = "big %d changed" % number
        head = {"a_small.txt": ["keep", "small changed", "tail"],
                "b_mid.txt": mid, "c_big.txt": big}
        repo = Repo(base)
        head_sha = repo.commit(head)
        out = render_diff(repo.dir, repo.base, head_sha, context=12, limit=400)
        self.assertIn("     2|+small changed\n", out)
        self.assertIn("diff-truncated", out)
        self.assertIn("diff-elided: c_big.txt (", out)
        self.assertTrue(out.endswith("\n"), out[-60:])
        for line in out.splitlines():
            self.assertTrue(
                line.startswith(("diff --git ", "index ", "--- ", "+++ ",
                                 "@@ ", "diff-elided", "diff-truncated"))
                or re.match(r"\s*\d+\|[+ ]", line)
                or line.startswith("      |-"),
                "mid-text cut leaked: %r" % line,
            )
        binary = Repo({"d_bin.dat": b"\x00\x01\x02"})
        binary_head = binary.commit({"d_bin.dat": b"\x00\x01\x03"})
        rendered = render_diff(binary.dir, binary.base, binary_head,
                               context=12, limit=DIFF_CHAR_LIMIT)
        self.assertIn("diff --git a/d_bin.dat b/d_bin.dat\n", rendered)
        self.assertIn("Binary files a/d_bin.dat and b/d_bin.dat differ\n",
                      rendered)
        empty = Repo({"e.txt": ["same"]})
        empty_head = empty.commit({"e.txt": ["same"]})
        self.assertEqual(
            render_diff(empty.dir, empty.base, empty_head, context=12,
                        limit=DIFF_CHAR_LIMIT), "")


class BoundedDiagnosticsTests(unittest.TestCase):
    """Pin the degraded-path diagnostics that no fixture path exercises."""

    def test_diff_name_keeps_embedded_b_slash_and_quotes(self):
        self.assertEqual(
            _diff_name("diff --git a/x b/y.txt b/x b/y.txt\n"), "x b/y.txt")
        self.assertEqual(
            _diff_name('diff --git "a/x \\"y" "b/x \\"y"\n'), 'x "y')

    def test_bounded_render_always_marks_a_cut(self):
        text = (
            "diff --git a/a.txt b/a.txt\n"
            "--- a/a.txt\n"
            "+++ b/a.txt\n"
            "@@ -1 +1 @@\n"
            "     1|+%s\n"
            "diff --git a/b.txt b/b.txt\n"
            "--- a/b.txt\n"
            "+++ b/b.txt\n"
            "@@ -1 +1 @@\n"
            "     1|+%s\n"
        ) % ("a" * 250, "b" * 250)
        for limit in (80, 120, 160):
            out = _bounded(text, limit)
            self.assertLessEqual(len(out), limit)
            self.assertIn("diff-truncated", out)

    def test_bounded_render_honours_limit_below_marker(self):
        out = _bounded(
            "diff --git a/a.txt b/a.txt\n"
            "--- a/a.txt\n"
            "+++ b/a.txt\n"
            "@@ -1 +1 @@\n"
            "     1|+%s\n" % ("x" * 100),
            10,
        )
        self.assertLessEqual(len(out), 10)


class C4Tests(unittest.TestCase):
    """C4: the three diff builds call render_diff and no bare git diff remains.

    Worker.context (src/sofa/implement.py:888), Delivery._advance
    (src/sofa/delivery.py:521) and Promote.review (src/sofa/promote.py:116)
    must route context["diff"] through render_diff. Red until implement; the
    post-implement check-build makes them green.
    """

    def test_c4_worker_context_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(implement.Worker.context)
        self.assertIn("render_diff", source)
        self.assertNotIn("self.git(tree, \"diff\",", source)

    def test_c4_delivery_advance_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(delivery.Delivery._advance)
        self.assertIn("render_diff", source)
        self.assertNotIn("git(tree, \"diff\", \"--no-ext-diff\",", source)

    def test_c4_promote_review_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(promote.Promoter.review)
        self.assertIn("render_diff", source)
        self.assertNotIn("self.git(tree, \"diff\",", source)


class C7Tests(unittest.TestCase):
    """C7: control bytes stripped, tab kept, --no-color honoured."""

    def test_c7_controls_stripped_tab_kept(self):
        base = ["a\tb", "e\x1b[31mred\x1b[0m", "bel\x07l", "v\x0bw\x0cx",
                "ne\x85xt"]
        head = ["a\tb", "e[31mred[0m", "bell", "plain"]
        repo = Repo({"f.txt": base})
        head_sha = repo.commit({"f.txt": head})
        out = render_diff(repo.dir, repo.base, head_sha, context=12,
                          limit=DIFF_CHAR_LIMIT)
        for code in range(32):
            if code not in (9, 10):
                self.assertNotIn(chr(code), out)
        self.assertNotIn("\x7f", out)
        self.assertNotIn("\x85", out)
        self.assertIn("     1| a\tb\n", out)
        stripped = number_diff(CONTROL_DIFF)
        for token in ("\x00", "\x1b", "\r", "\x07", "\x0b", "\x0c"):
            self.assertNotIn(token, stripped)
        self.assertIn("\t", stripped)
        self.assertIn("     1|+a\tb[31m\n", stripped)
        self.assertIn("      |-xy\n", stripped)
        self.assertIn("     2| nul\n", stripped)


if __name__ == "__main__":
    unittest.main()