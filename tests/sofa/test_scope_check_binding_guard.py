"""C8 guard: both process docs must bind scope-check for the scope step.

Criterion C8: the `scope-check` registry row in
docs/design/process-definition.md and the skills table in
config/skills/process/README.md must name the scope-check skill -- not
classify-work-items -- for the scope decision step, while the classify
rows keep their bindings.

Protects the "Document scope-check skill binding" touchpoints:
- docs/design/process-definition.md:87 registry row skill cell
- config/skills/process/README.md:15-16 step/skill table row

Wrong change caught: the scope-check row keeps (or the README row names)
classify-work-items, or a neighbouring row is flipped instead.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESS_DEFINITION = REPO_ROOT / "docs" / "design" / "process-definition.md"
SKILLS_README = REPO_ROOT / "config" / "skills" / "process" / "README.md"


def _step_registry_rows(text):
    """Return the step registry rows, keyed by their backticked id cell."""
    start = text.split("### Step registry", 1)[1]
    section = start.split("### Sensor signals", 1)[0]
    rows = {}
    for line in section.splitlines():
        if line.startswith("| `") and line.rstrip().endswith("|"):
            cells = [cell.strip() for cell in line.split("|")][1:-1]
            rows[cells[0]] = cells
    return rows


def _skills_table_rows(text):
    """Return the two-cell rows of the process README step/skill tables."""
    rows = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped.split("|")][1:-1]
            if len(cells) == 2:
                rows.append(cells)
    return rows


class ScopeCheckBindingGuard(unittest.TestCase):
    """C8 acceptance sensor: red until the scope-check binding lands."""

    def test_c8_both_docs_name_scope_check_for_the_scope_step(self):
        rows = _step_registry_rows(PROCESS_DEFINITION.read_text(encoding="utf-8"))
        self.assertIn("`scope-check`", rows, "step registry lost the scope-check row")
        self.assertEqual(
            rows["`scope-check`"][3],
            "`scope-check`",
            "scope-check row must bind the scope-check skill, "
            "not classify-work-items",
        )
        self.assertEqual(
            rows["`classify`"][3],
            "`classify-work-items`",
            "classify row must keep binding classify-work-items",
        )
        self.assertEqual(
            rows["`classify-indirect`"][3],
            "`classify-indirect`",
            "classify-indirect row must keep binding classify-indirect",
        )

        table = _skills_table_rows(SKILLS_README.read_text(encoding="utf-8"))
        scope_rows = [cells for cells in table if "scope-check" in cells[1]]
        self.assertTrue(
            scope_rows,
            "skills table must have a row naming scope-check for the scope step",
        )
        for cells in scope_rows:
            self.assertIn(
                "scope",
                cells[0].lower(),
                "scope-check skill must sit on the scope decision step row",
            )
        self.assertTrue(
            any(
                "classify-work-items" in cells[1] and "classify" in cells[0].lower()
                for cells in table
            ),
            "classification row must keep naming classify-work-items",
        )
