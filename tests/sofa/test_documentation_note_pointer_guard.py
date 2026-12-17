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


def _ends_pointer_block(line: str) -> bool:
    """A line ends the pointer block unless it is an indented continuation."""
    if not line.strip():
        return True
    return line.startswith("  ") and not line.startswith("   ")


class DocumentationNotePointerGuard(unittest.TestCase):
    def test_the_note_points_at_requirements_section_seven_as_a_summary(self):
        lines = NOTE.read_text(encoding="utf-8").splitlines()
        starts = [
            index
            for index, line in enumerate(lines)
            if "docs/design/requirements.md" in line
        ]
        self.assertEqual(
            len(starts), 1, "the note names docs/design/requirements.md once"
        )
        start = starts[0]
        block = lines[start : start + 2]
        self.assertEqual(len(block), 2, "the pointer keeps its one-line summary")
        text = " ".join(block)
        self.assertTrue(any(marker in text for marker in SECTION_SEVEN))
        for topic in TOPICS:
            self.assertIn(topic, text)
        self.assertIn("never a competing copy", text)
        for line in block:
            self.assertNotIn("must", line)
            self.assertNotIn("refus", line)
        if start + 2 < len(lines):
            self.assertTrue(
                _ends_pointer_block(lines[start + 2]),
                "the pointer block spans exactly two lines",
            )
