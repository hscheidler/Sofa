"""The build-and-check-commands note carries the enforced merge-gate checks.

The graph tests prove the note is wired into the memory graph (key matches the
filename, links resolve, no orphan) but never read its body: a note that drops
one of the three configured checks, narrows the suite below the full test_*.py
glob, files itself expired or inactive, or loses the pointer to conventions
(the authority it cites) leaves agents following a weaker gate while every
graph test stays green. Red until the note exists, green once it does.
"""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
MEMORY = ROOT / ".sofa" / "memory"
NOTE = MEMORY / "build-and-check-commands.md"
FRONT = "---"
COMMAND_TOKENS = (
    "ruff check",
    "mypy",
    "unittest",
    "discover",
    "-s tests",
    "-t .",
    "test_*.py",
)


def parsed_note():
    lines = NOTE.read_text(encoding="utf-8").splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == FRONT), None)
    if end is None:
        raise AssertionError("unterminated front matter: " + str(NOTE))
    front = yaml.safe_load("\n".join(lines[1:end])) or {}
    return front, "\n".join(lines[end + 1:])


class BuildAndCheckCommandsNoteTests(unittest.TestCase):
    def test_the_note_carries_the_three_checks_and_cites_conventions(self):
        self.assertTrue(NOTE.is_file(), "build-and-check-commands note is missing")
        front, body = parsed_note()
        self.assertEqual(front.get("schema"), 1)
        self.assertEqual(front.get("status"), "active")
        self.assertIsNone(front.get("expires"))
        self.assertIn("conventions", front.get("links") or [])
        self.assertIn("inventory", front.get("links") or [])
        for token in COMMAND_TOKENS:
            self.assertIn(token, body)
        self.assertIn("conventions.md", body, "note must cite conventions.md")
        conventions = (MEMORY / "conventions.md").read_text(encoding="utf-8")
        for token in COMMAND_TOKENS:
            self.assertIn(token, conventions, "cited authority lost its Checks block")


if __name__ == "__main__":
    unittest.main()
