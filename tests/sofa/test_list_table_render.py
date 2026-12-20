"""Contract guards for sofa.tasklist.render_table.

Added by protect-tests before render_table exists. Every case below must fail
against the reverted base (no render_table in src/sofa/tasklist.py) and pass
at head: the cases pin the documented table contract, not current output.
"""

import unittest

from sofa import tasklist


def _row(**overrides):
    base = {
        "id": "T-1",
        "title": "t",
        "priority": 2,
        "type": "task",
        "step": "implement",
        "dependents": 0,
    }
    base.update(overrides)
    return base


class ControlCharacterTitlesOneLine(unittest.TestCase):
    def test_control_characters_in_title_stay_on_one_flattened_line(self):
        rows = [
            _row(id="T-1", title="a\rb\nc\td"),
            _row(id="T-2", title="plain"),
        ]
        out = tasklist.render_table(rows)
        self.assertIsInstance(out, str)
        self.assertTrue(out.endswith("\n"))
        self.assertEqual(out.count("\n"), 4)
        self.assertNotIn("\r", out)
        self.assertNotIn("\t", out)
        self.assertEqual(out.count("T-1"), 1)
        self.assertEqual(out.count("T-2"), 1)
        self.assertIn("a b c d", out)


class EmptyQueueHeaderAndDashes(unittest.TestCase):
    def test_zero_rows_print_header_and_dashes_only(self):
        out = tasklist.render_table([])
        self.assertIsInstance(out, str)
        self.assertTrue(out.endswith("\n"))
        lines = out.splitlines()
        self.assertEqual(
            lines[0], "taskid  title  priority  type  next step  dependents"
        )
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1])
        self.assertTrue(set(lines[1]) <= {"-", " "})
