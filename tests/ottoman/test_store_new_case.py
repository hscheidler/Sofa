"""Guards for the catch-and-report memory_search contract (criteria c1, c2, c3, g1, g2).

Written from the task's documented contract, never from current output: a bulk
scan over memory/*.md must survive a corrupt note by naming it and continuing,
and the caller-visible shape on a clean store must not move.
"""

import tempfile
import unittest
from pathlib import Path

from ottoman import IssueError, Tracker


class CorruptMemoryNoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")

    def _write_note(self, name, text):
        (self.tracker.memory_dir / name).write_text(text, encoding="utf-8")

    def test_memory_search_with_no_problems_kwarg_skips_a_corrupt_note_logs_one_warning_and_returns_the_rest(self):
        # c1-bulk-scan-continues: one damaged note must not cost the scan the
        # other notes; the corrupt file is named once on the logger.
        self.tracker.memory_put("good-note", "clean text")
        self._write_note("broken-note.md", "no front matter here\n")
        with self.assertLogs("ottoman.store", level="WARNING") as logs:
            try:
                found = self.tracker.memory_search()
            except IssueError as exc:
                # A guard must go red as a failing assertion, not as a bare error: the contract under test is
                # that one corrupt note is named and the scan continues, so raising here is the defect itself.
                self.fail(f"one corrupt note aborted the bulk scan: {exc}")
        self.assertEqual([note["key"] for note in found], ["good-note"])
        self.assertEqual(found[0]["text"], "clean text")
        self.assertEqual(len(logs.output), 1, logs.output)
        self.assertIn("broken-note.md", logs.output[0])


class MemorySearchProblemReportingTests(unittest.TestCase):
    """The remaining guards: one reported problem per bad note, and the clean-store caller shape unchanged."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")

    def _write_note(self, name, text):
        (self.tracker.memory_dir / name).write_text(text, encoding="utf-8")

    def test_memory_search_collects_one_corrupt_note_problem_per_bad_note(self):
        # c2-problem-named: problems=[] gets exactly one 'corrupt memory note
        # <name>:' string per bad note, and nothing raises.
        self._write_note("bad-one.md", "no front matter here\n")
        self._write_note("bad-two.md", "---\nschema: 1\nkey: bad-two\n")
        problems = []
        found = self.tracker.memory_search(problems=problems)
        self.assertEqual(found, [])
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all(row.startswith("corrupt memory note ") for row in problems), problems)
        self.assertTrue(any(row.startswith("corrupt memory note bad-one.md:") for row in problems), problems)
        self.assertTrue(any(row.startswith("corrupt memory note bad-two.md:") for row in problems), problems)

    def test_memory_search_names_a_note_with_non_list_links_instead_of_skipping_it(self):
        # c3-non-list-links-named: links: 'a' is the note's own defect and is
        # reported, never silently skipped and never an iteration error.
        self._write_note("scalar-links.md",
                         "---\nschema: 1\nkey: scalar-links\nlinks: 'a'\n---\n\ntext\n")
        problems = []
        self.tracker.memory_search(problems=problems)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("memory/scalar-links.md", problems[0])
        self.assertIn("links", problems[0])

    def test_memory_search_names_a_note_whose_front_matter_is_not_a_mapping(self):
        # The non-mapping branch: _split_master returns whatever yaml.safe_load produced, so a scalar or list
        # front matter reaches memory_search as a non-dict. It is named and skipped, never left to reach
        # front.get('expires') and crash the scan the branch exists to keep alive.
        self.tracker.memory_put("good-note", "clean text")
        self._write_note("scalar-front.md", "---\njust-a-scalar\n---\n\nbody\n")
        self._write_note("list-front.md", "---\n- a\n- b\n---\n\nbody\n")
        problems = []
        found = self.tracker.memory_search(problems=problems)
        self.assertEqual([note["key"] for note in found], ["good-note"])
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(any(row.startswith("corrupt memory note scalar-front.md:")
                            and "front matter is not a mapping" in row for row in problems), problems)
        self.assertTrue(any(row.startswith("corrupt memory note list-front.md:")
                            and "front matter is not a mapping" in row for row in problems), problems)

    def test_memory_search_clean_store_shape_stays_list_of_dicts_with_key_text_and_front_fields(self):
        # g1-existing-memory-tests: return shape stays a list of dicts with
        # key/text/front fields; the note fields are spread, not nested.
        self.tracker.memory_put("ledger-theory", "The ledger is append-only.")
        self.tracker.memory_put("other-note", "Second body.")
        found = self.tracker.memory_search()
        self.assertIsInstance(found, list)
        self.assertEqual([note["key"] for note in found], ["ledger-theory", "other-note"])
        for note in found:
            self.assertIsInstance(note, dict)
            self.assertIn("text", note)
            self.assertIn("status", note)
            self.assertIn("links", note)
        self.assertEqual(found[0]["text"], "The ledger is append-only.")

    def test_memory_search_clean_store_caller_shape_unchanged(self):
        # g2-storage-consumers: the two src/sofa/storage.py callers, memory_keys and memory_linked, must keep
        # working through Store - a no-kwarg scan, link= filtering, and a corrupt note that is named on the
        # logger instead of raised into the caller. Driving Store, not Tracker, is what puts those two lines
        # under the test: a change to storage.py has to be able to turn this red.
        from sofa.storage import Store
        store = Store(Path(self.tmp.name))
        store.tracker.memory_put("hub-note", "hub", links=["spoke-note"])
        store.tracker.memory_put("spoke-note", "spoke")
        self.assertEqual(store.memory_keys(), ["hub-note", "spoke-note"])
        linked = store.memory_linked("spoke-note")
        self.assertEqual([note["key"] for note in linked], ["hub-note"])
        self.assertEqual(linked[0]["links"], ["spoke-note"])
        self._write_note("broken-note.md", "no front matter here\n")
        with self.assertLogs("ottoman.store", level="WARNING"):
            self.assertEqual(store.memory_keys(), ["hub-note", "spoke-note"])


class MemoryGetFailFastTests(unittest.TestCase):
    """c4-memory-get-still-raises: the single-note read keeps failing fast."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")

    def test_memory_get_on_a_corrupt_note_still_raises_issue_error(self):
        # c4-memory-get-still-raises (operator answer sofa-ighmdu5qu7wo3kta):
        # the bulk scan catches and reports a corrupt note; asking for one
        # note by key must still raise IssueError, never return a silent
        # miss. Written from the documented fail-fast contract, not from
        # head output, so harmonising memory_get with the lenient bulk scan
        # turns this case red.
        (self.tracker.memory_dir / "broken-note.md").write_text(
            "no front matter here\n", encoding="utf-8")
        with self.assertRaises(IssueError):
            self.tracker.memory_get("broken-note")
        # Fail-fast is a read, not a repair: the corrupt note's bytes stay as
        # the operator wrote them, so the refusal can never hide a rewrite.
        self.assertEqual(
            (self.tracker.memory_dir / "broken-note.md").read_text(encoding="utf-8"),
            "no front matter here\n")


if __name__ == "__main__":
    unittest.main()
