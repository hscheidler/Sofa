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


POPULATED_HEADER = "taskid  title  priority  type  next step  dependents"
POPULATED_RULE = "------  -----  --------  ----  ---------  ----------"
# Column windows for cells no wider than their header: (start, end). Pinned so
# reordered, re-aligned or re-joined columns cannot reach a terminal unnoticed.
WINDOWS = ((0, 6), (8, 13), (15, 23), (25, 29), (31, 40), (42, 52))


class PopulatedRowColumnContract(unittest.TestCase):
    def test_cells_follow_header_order_and_right_align_named_columns(self):
        out = tasklist.render_table([_row()])
        lines = out.splitlines()
        self.assertEqual(lines[0], POPULATED_HEADER)
        self.assertEqual(lines[1], POPULATED_RULE)
        self.assertEqual(len(lines), 3)
        data = lines[2]
        self.assertEqual(len(data), len(POPULATED_HEADER))
        cells = [data[start:end] for start, end in WINDOWS]
        self.assertEqual(
            [cell.strip() for cell in cells],
            ["T-1", "t", "2", "task", "implement", "0"],
        )
        self.assertTrue(cells[2].startswith(" ") and cells[2].endswith("2"))
        self.assertTrue(cells[5].startswith(" ") and cells[5].endswith("0"))
        self.assertTrue(cells[0].startswith("T-1") and cells[0].endswith(" "))
        self.assertTrue(cells[3].startswith("task") and cells[3].endswith(" "))
        for (_, end), (start, _) in zip(WINDOWS, WINDOWS[1:]):
            self.assertEqual(data[end:start], "  ")

    def test_multi_digit_priority_stays_right_aligned_in_its_column(self):
        out = tasklist.render_table([_row(priority=12, dependents=3)])
        data = out.splitlines()[2]
        self.assertEqual(data[15:23], "      12")
        self.assertEqual(data[42:52], "         3")
