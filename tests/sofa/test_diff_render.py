"""Acceptance sensors for the numbered diff renderer (done criteria C1-C7).

src/sofa/diff.py is created by the implementation step and must satisfy these
cases unmodified; they are the pre-implementation sensors for the task.
Carries C1 byte-exact numbering, C2 12-line context window at head, C3
head-number citation for an added line, C6 elide/truncate/binary/empty
degradation, and C7 control stripping with tab preserved and --no-color
honoured.
"""

import contextlib
import inspect
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import candidate_checks
from sofa import delivery, implement, promote
from sofa.diff import (DIFF_CHAR_LIMIT, DIFF_CONTEXT_LINES, _bounded, _diff_name,
                        number_diff, render_diff)


REPO_ROOT = Path(__file__).resolve().parents[2]
DIFF_BASE_RENDER_CALL = 'diff = render_diff(tree, self.diff_base(tree, base, head), head,'
DELIVERY_RENDER_CALL = ('diff = render_diff(tree, d["base"], head, '
                        'context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)')
HELPER_RENDER_CALL = ('return render_diff(tree, base, head, '
                      'context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)')


def worktree_source(relative):
    """Read candidate worktree bytes for differential proof, never an import cache."""
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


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

    def assert_numbered_window(self, source):
        """The call must carry the numbered 12-line window and the char bound, not a bare default.

        A pin on the call text alone leaves the kwargs free: a dropped context=DIFF_CONTEXT_LINES or
        limit=DIFF_CHAR_LIMIT renders a different window at a site while every call-text pin still passes.
        """
        self.assertIn("render_diff", source)
        self.assertIn("context=DIFF_CONTEXT_LINES", source)
        self.assertIn("limit=DIFF_CHAR_LIMIT", source)

    def test_c4_worker_context_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(implement.Worker.context)
        self.assert_numbered_window(source)
        self.assertNotIn("self.git(tree, \"diff\",", source)
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/implement.py"))

    def test_c4_delivery_advance_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(delivery.Delivery._advance)
        # The transition renders the range itself with the numbered window and the char bound, so the pin
        # holds on the function the criterion names, not only on a helper it delegates to.
        self.assert_numbered_window(source)
        # The named degrade path stays, and keeps the same numbered window.
        helper = getattr(delivery, "render_diff_or_empty", None)
        self.assertIsNotNone(helper, "delivery.render_diff_or_empty must exist")
        self.assert_numbered_window(inspect.getsource(helper))
        self.assertIn("render_diff(tree, d[\"base\"], head", source)
        # Narrowed to the bare base..head build this change replaces; the surviving --name-only argv
        # answers a different question (which sources the change touched) and stays.
        self.assertNotIn("git(tree, \"diff\", \"--no-ext-diff\", d[\"base\"], head)", source)
        self.assertIn(DELIVERY_RENDER_CALL, worktree_source("src/sofa/delivery.py"))
        self.assertIn(HELPER_RENDER_CALL, worktree_source("src/sofa/delivery.py"))

    def test_c4_promote_review_calls_render_diff_not_bare_git_diff(self):
        source = inspect.getsource(promote.Promoter.review)
        self.assert_numbered_window(source)
        self.assertNotIn("self.git(tree, \"diff\",", source)
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/promote.py"))


class DiffFlowTests(unittest.TestCase):
    """C4 flow: the rendered text reaches context["diff"], and a failed render degrades visibly.

    The source-level C4 cases pin the call text; these cases pin the value and the degrade
    path, so a refactor that drops the assignment, the fallback or its record fails here.
    """

    @staticmethod
    def worker(repo, records):
        worker = implement.Worker.__new__(implement.Worker)
        worker.log = lambda *args, **kwargs: records.append((args, kwargs))
        # context reads the range through git and diff_base before it renders; a __new__ fixture has neither,
        # so the patched render_diff was never reached and every value assertion here was unreachable.
        worker.git = lambda tree, *args: repo.base
        worker.diff_base = lambda tree, base, head: base
        return worker

    @staticmethod
    def promoter(repo, seen, events):
        promoter = promote.Promoter.__new__(promote.Promoter)
        promoter.risk = {"medium": {"review_perspectives": ["review-behavior"],
                                    "reviewers_max": 1}}
        promoter.severity = {}
        promoter.log = lambda *args, **kwargs: events.append(args)
        promoter.finalize = lambda run, out: None
        promoter.project_validate = lambda task, m, nxt, **kwargs: nxt
        # The review path touches the store on a follow-up or a probe; a __new__ fixture has none, so
        # a store double keeps that path reachable instead of failing on an unbound attribute.
        promoter.store = mock.Mock()
        # review reads the head through git and the range through diff_base before it renders; the __new__
        # fixture had neither, so the render call raised before the patched render_diff and the value pins
        # could not hold.
        promoter.git = lambda tree, *args: repo.base

        def model_turn(task, step, context, **kwargs):
            seen.update(context)
            return {"verdict": "LGTM", "change_risk": "low", "evidence": "read the diff",
                    "findings": []}, "run"

        promoter.model_turn = model_turn
        return promoter

    def test_worker_context_carries_the_rendered_diff(self):
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/implement.py"))
        repo = Repo({"f.txt": ["a"]})
        records = []
        m = {"impl": {"base": repo.base}}
        with mock.patch.object(implement, "render_diff", create=True, return_value="MARKER-DIFF\n"):
            ctx = self.worker(repo, records).context(
                {"id": "t1", "title": "t", "description": "d"}, m,
                "verify-quality", repo.dir)
        self.assertEqual(ctx["diff"], "MARKER-DIFF\n")
        self.assertEqual(records, [])

    def test_worker_context_degrades_to_empty_diff_and_logs(self):
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/implement.py"))
        repo = Repo({"f.txt": ["a"]})
        records = []
        m = {"impl": {"base": repo.base}}
        with mock.patch.object(implement, "render_diff", create=True, side_effect=ValueError("unrenderable")):
            ctx = self.worker(repo, records).context(
                {"id": "t1", "title": "t", "description": "d"}, m,
                "verify-quality", repo.dir)
        self.assertEqual(ctx["diff"], "")
        self.assertEqual((ctx["base"], ctx["head"]), (repo.base, repo.base))
        self.assertEqual(records[0][0], ("implement.diff_unrenderable",))
        self.assertEqual(records[0][1]["issue"], "t1")
        # The degraded packet is self-describing: the empty diff travels with the typed failure, so
        # "render failed" is distinguishable in-context from "the range carries no changes".
        self.assertTrue(ctx["diff_error"].startswith("ValueError: unrenderable"))

    def test_delivery_fallback_returns_empty_and_notes_the_error(self):
        self.assertIn(HELPER_RENDER_CALL, worktree_source("src/sofa/delivery.py"))
        repo = Repo({"f.txt": ["a"]})
        noted = []
        with mock.patch.object(delivery, "render_diff", create=True, side_effect=ValueError("unrenderable")):
            out = delivery.render_diff_or_empty(repo.dir, repo.base, repo.base, note=noted.append)
        self.assertEqual(out, "")
        self.assertEqual(len(noted), 1)
        self.assertIsInstance(noted[0], ValueError)
        self.assertIn("render_diff(tree, d[\"base\"], head", inspect.getsource(delivery.Delivery._advance))
        advance = inspect.getsource(delivery.Delivery._advance)
        self.assertIn("note_unrenderable", advance)
        self.assertIn('"diff unrenderable"', advance)

    def test_delivery_render_diff_or_empty_returns_the_numbered_diff(self):
        self.assertIn(HELPER_RENDER_CALL, worktree_source("src/sofa/delivery.py"))
        repo = Repo({"f.txt": ["a", "c"]})
        head = repo.commit({"f.txt": ["a", "b", "c"]})
        self.assertIn("     2|+b\n", delivery.render_diff_or_empty(repo.dir, repo.base, head))

    def test_promote_review_carries_the_rendered_diff(self):
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/promote.py"))
        repo = Repo({"f.txt": ["a"]})
        seen, events = {}, []
        promoter = self.promoter(repo, seen, events)
        m = {"impl": {"tree": repo.dir, "base": repo.base},
             "assessment": {"change_risk": "medium"}, "done_criteria": []}
        with mock.patch.object(promote, "render_diff", create=True, return_value="MARKER-DIFF\n"):
            self.assertEqual(promoter.review({"id": "t1", "title": "t", "description": "d"}, m),
                             "merge")
        self.assertEqual(seen["diff"], "MARKER-DIFF\n")
        self.assertNotIn(("promote.diff_unrenderable",), events)

    def test_promote_review_degrades_to_empty_diff_and_logs(self):
        self.assertIn(DIFF_BASE_RENDER_CALL, worktree_source("src/sofa/promote.py"))
        repo = Repo({"f.txt": ["a"]})
        seen, events = {}, []
        promoter = self.promoter(repo, seen, events)
        m = {"impl": {"tree": repo.dir, "base": repo.base},
             "assessment": {"change_risk": "medium"}, "done_criteria": []}
        with mock.patch.object(promote, "render_diff", create=True, side_effect=ValueError("unrenderable")):
            self.assertEqual(promoter.review({"id": "t1", "title": "t", "description": "d"}, m),
                             "merge")
        self.assertEqual(seen["diff"], "")
        self.assertEqual((seen["base"], seen["head"]), (repo.base, repo.base))
        self.assertIn(("promote.diff_unrenderable",), events)
        self.assertTrue(seen["diff_error"].startswith("ValueError: unrenderable"))


class DeliveryAdvanceFlowTests(unittest.TestCase):
    """C4 flow at the delivery surface: the rendered text reaches context["diff"] and a failed render degrades.

    These drive Delivery._advance itself, not the render_diff_or_empty helper, so a refactor that keeps
    the render call but drops the context assignment, or breaks the note_unrenderable body, fails here.
    """

    def drive(self, **render):
        seen = {}
        task = {"id": "t1", "description": "d", "status": "in_progress",
                "assignee": "sofa-delivery", "labels": [], "metadata": {"sofa": {}}}
        m = task["metadata"]["sofa"]
        # criteria() refuses an empty list ("expected list: criteria"), so the transition is driven with
        # the one done criterion this task carries; the digest binds the same list the metadata holds.
        criterion_rows = [{"id": "C4", "kind": "executable",
                           "artifact": "tests/sofa/test_diff_render.py",
                           "check": "the rendered diff reaches context[\"diff\"]",
                           "expected": "the numbered diff"}]
        m.update(next_step="related-tasks", done_criteria=criterion_rows, assessment={}, parent=None,
                 touchpoints=[], required_links=[])
        m["delivery"] = dict(version="v", base="b" * 40, head="h" * 40, round=0, history=[],
                             workspace="task-t1", inputs=delivery.digest([criterion_rows, {}, None, []]))
        db = mock.Mock()
        db.execute.return_value.fetchone.return_value = (0,)
        ledger = mock.Mock()
        ledger.transaction.return_value = contextlib.nullcontext(db)
        ledger.check_holds.return_value = None
        ledger.active_event.return_value = None
        store = mock.Mock()
        store.issue.return_value = task
        coordinator = delivery.Delivery.__new__(delivery.Delivery)
        coordinator.version = "v"
        coordinator.state = Path("/nonexistent-state")
        coordinator.ledger = ledger
        coordinator.store = store
        coordinator.capacity = lambda: None

        def model(name, item, context, **kwargs):
            seen.update(context)
            seen["step"] = name
            return {"related": [], "evidence": "none"}, "run"

        coordinator.model = model
        tree = Path("/nonexistent-state/work/task-t1")
        with mock.patch.object(delivery, "render_diff", create=True, **render), \
                mock.patch.object(delivery, "workspace", return_value=tree), \
                mock.patch.object(delivery, "clean", return_value=None), \
                mock.patch.object(delivery, "files_at", return_value={}), \
                mock.patch.object(delivery, "git", return_value=""), \
                mock.patch.object(delivery, "persist", return_value=None), \
                mock.patch.object(delivery, "cursor_labels", return_value=[]), \
                mock.patch("sofa.recovery.current_operation") as op:
            op.get.return_value = None
            nxt = coordinator._advance("t1", False)
        return nxt, seen, m["delivery"]

    def test_delivery_advance_carries_the_rendered_diff(self):
        self.assertIn(DELIVERY_RENDER_CALL, worktree_source("src/sofa/delivery.py"))
        nxt, seen, d = self.drive(return_value="MARKER-DIFF\n")
        self.assertEqual(nxt, "protect-tests")
        self.assertEqual(seen["diff"], "MARKER-DIFF\n")
        self.assertEqual((seen["base"], seen["head"]), (d["base"], d["head"]))
        self.assertEqual([h for h in d["history"] if h.get("note")], [])

    def test_delivery_advance_degrades_and_records_the_failure(self):
        self.assertIn(DELIVERY_RENDER_CALL, worktree_source("src/sofa/delivery.py"))
        nxt, seen, d = self.drive(side_effect=ValueError("unrenderable"))
        self.assertEqual(nxt, "protect-tests")
        self.assertEqual(seen["diff"], "")
        self.assertEqual((seen["base"], seen["head"]), (d["base"], d["head"]))
        note, = [h for h in d["history"] if h.get("note") == "diff unrenderable"]
        self.assertEqual(note["step"], "related-tasks")
        self.assertTrue(note["error"].startswith("ValueError: unrenderable"))
        self.assertLessEqual(len(note["error"]), 200)
        self.assertIn(note, seen["previous"])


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