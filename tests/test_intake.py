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
