"""Guard done criterion c4: point the documentation note at Requirements §7.

Task sofa-b9f7f625b68bec4870ee2a7c1d09dc9d promises that
.sofa/memory/documentation.md names docs/design/requirements.md §7 for
admission, author, reader and staleness, as a pointer plus a one-line
summary (memory rule 1), never a competing copy of the normative rules.
"""

import unittest
from pathlib import Path

NOTE = Path(__file__).resolve().parents[2] / ".sofa" / "memory" / "documentation.md"
SECTION_SEVEN = ("§7", "section 7")
TOPICS = ("admission", "author", "reader", "staleness")


class DocumentationNotePointerGuard(unittest.TestCase):
    def test_the_note_points_at_requirements_section_seven_as_a_summary(self):
        body = NOTE.read_text(encoding="utf-8")
        self.assertIn("docs/design/requirements.md", body)
        self.assertTrue(any(marker in body for marker in SECTION_SEVEN))
        for topic in TOPICS:
            self.assertIn(topic, body)
        self.assertIn("never a competing copy", body)
        pointer_lines = [
            line for line in body.splitlines() if "requirements.md" in line
        ]
        for line in pointer_lines:
            self.assertNotIn("must", line)
            self.assertNotIn("refus", line)
