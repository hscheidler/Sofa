"""Guard for criterion c11: the absent block stays truthful about the quality scans.

The rewritten absent entry must keep the engine-absent claim (trigger engine
still unimplemented, so no schedule fires), name code-quality-heatmap,
quality-review-scan and cross-cutting-review-scan as declared-but-unbound, name
compute-heatmap, rank-quality-areas, select-review-skill, review-quality-area
and monthly-cross-cutting-review as unimplemented, and keep the
ktlo-producer, refactoring-producer and self-improvement mention.
"""

import unittest
from pathlib import Path

import yaml

CONFIG_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "process" / "process.sofa.yaml"
)
QUALITY_SCANS = (
    "code-quality-heatmap",
    "quality-review-scan",
    "cross-cutting-review-scan",
)
QUALITY_STEPS = (
    "compute-heatmap",
    "rank-quality-areas",
    "select-review-skill",
    "review-quality-area",
    "monthly-cross-cutting-review",
)
HISTORICAL = ("ktlo-producer", "refactoring-producer", "self-improvement")


def absent_text() -> str:
    with CONFIG_PATH.open(encoding="utf-8") as handle:
        profile = yaml.safe_load(handle)
    return "\n".join(profile["absent"])


class AbsentEntryQualityScansGuard(unittest.TestCase):
    """Pins the absent block against the named wrong rewrites of c11."""

    def test_absent_entry_keeps_engine_absence(self):
        text = absent_text()
        self.assertIn("trigger engine", text)
        self.assertIn("no schedule fires", text)

    def test_absent_entry_names_quality_scans_declared_but_unbound(self):
        text = absent_text()
        for name in QUALITY_SCANS + HISTORICAL:
            self.assertIn(name, text)
        self.assertIn("unbound", text)

    def test_absent_entry_names_the_unimplemented_quality_steps(self):
        text = absent_text()
        for name in QUALITY_STEPS:
            self.assertIn(name, text)
        self.assertIn("unimplemented", text)


if __name__ == "__main__":
    unittest.main()
