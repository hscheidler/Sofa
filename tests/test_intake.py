import unittest

from sofa.beads import BeadsError
from sofa.intake import import_records, proposals


class IntakeTests(unittest.TestCase):
    def test_line_shifts_preserve_ids_and_shared_context(self):
        source = (b"# TODO\n## Storage\nMeasure recovery first.\n- Fix metadata\n  - nested constraint\n"
                  b"Suggested fix: use a codec.\n- [x] Done\n## Other\n- Fix metadata\n"
                  b"## Not Tasks\n- Decided already\n")
        before = proposals(source, "first")
        after = proposals(b"\n" + source, "second")
        self.assertEqual(len(before), 2)
        self.assertNotEqual(before[0]["id"], before[1]["id"])
        self.assertEqual([r["id"] for r in before], [r["id"] for r in after])
        self.assertEqual(before[0]["description"], "- Fix metadata\n  - nested constraint\nSuggested fix: use a codec.")
        self.assertEqual(before[0]["metadata"]["sofa"]["source"]["context"], ["Measure recovery first."])
        self.assertEqual(proposals(source, "first", [6, 4]), [before[0]])

    def test_ambiguous_entry_identity_is_not_silently_collapsed(self):
        with self.assertRaisesRegex(ValueError, "ambiguous TODO identity"):
            proposals(b"# Work\n- Same\n- Same\n  - different context\n", "abc")

    def test_conflicting_replay_never_adopts_unrelated_or_changed_content(self):
        from unittest.mock import Mock
        store = Mock()
        store.create.side_effect = BeadsError("POST", "issues", 409, {"code": "already_exists"})
        old, = proposals(b"# Tasks\n- Same title\n  - old context\n", "old")
        new = proposals(b"# Tasks\n- Same title\n  - new context\n", "new")
        store.issue.return_value = old
        with self.assertRaisesRegex(ValueError, "reconcile"):
            list(import_records(store, new))
        store.create.side_effect = BeadsError("POST", "issues", 503, {"code": "unavailable"})
        with self.assertRaises(BeadsError):
            list(import_records(store, new))

    def test_checkout_is_explicit_and_never_a_hardcoded_default(self):
        import contextlib
        import io
        import sys
        from pathlib import Path
        from unittest.mock import patch

        from sofa import intake

        module = Path(intake.__file__).read_text(encoding="utf-8")
        self.assertNotIn("/workspaces/b-tree", module)
        self.assertIn("--checkout", module)

        stderr = io.StringIO()
        argv = ["intake", "--workspace", "store", "--endpoint", "http://beads",
                "--token-file", "token", "--all"]
        with patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                intake.main()
        self.assertNotEqual(raised.exception.code, 0)
        self.assertIn("--checkout", stderr.getvalue())
        # parser.error prints the usage line (which itself lists [--checkout CHECKOUT])
        # before the message, so pin the error line: a reworded failure that no longer
        # names --checkout must redden C11 instead of hiding behind the usage text.
        error_lines = [line for line in stderr.getvalue().splitlines() if "error:" in line]
        self.assertTrue(error_lines, stderr.getvalue())
        self.assertIn("--checkout is required", "\n".join(error_lines))
