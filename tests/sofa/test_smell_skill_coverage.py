"""Coverage guards for ideas drawn from the refactoring and code-smell talks."""

from __future__ import annotations

import unittest
from pathlib import Path

from sofa import quality

ROOT = Path(__file__).resolve().parents[2]
SMELL = ROOT / "config" / "skills" / "smell"
CATALOG = ROOT / "docs" / "reference" / "code-smells.md"


def _skill(name: str) -> str:
    return " ".join((SMELL / name / "SKILL.md").read_text(encoding="utf-8").split())


class ImplementationSkillCoverageTests(unittest.TestCase):
    def test_implementation_skill_covers_talk_derived_analysis(self):
        text = _skill("map-implementation-smells")
        for needle in (
            "cyclomatic complexity/CCN",
            "function length",
            "duplicated code",
            "long function",
            "long parameter list",
            "parameter count",
            "callback hell",
            "excessive nesting",
            "nesting depth",
            "complicated or complex conditional expressions",
            "raw loops",
            "extract-function",
            "dead or unreachable code",
            "premature or speculative generalization",
            "data clumps",
            "magic number or literal",
            "global or mutable shared state",
            "misleading or stale comment",
            "comments should explain why",
            "mysterious name",
            "misuse-prone API",
            "improper localization of literals",
            "RAII",
            "Rule-of-Five",
            "const",
            "compiler warnings",
            "static-analysis warnings",
            "profilers",
            "transitional compatibility shims",
            "seams",
        ):
            self.assertIn(needle, text, needle)

    def test_implementation_smell_prompt_carries_complexity_analysis(self):
        skill, digest = quality._read_skill("map-implementation-smells")
        coordinator, _coordinator_digest = quality._read_skill(quality.COORDINATOR_SKILL)
        prompt = quality._smell_prompt("implementation", "map-implementation-smells",
                                       skill, coordinator, "scope", [])
        self.assertTrue(digest)
        self.assertIn("cyclomatic complexity/CCN", prompt)
        self.assertIn("raw loops", prompt)
        self.assertIn("compiler warnings", prompt)
        self.assertIn("static-analysis warnings", prompt)


class OtherSkillsCoverageTests(unittest.TestCase):
    def test_coordinator_covers_metrics_and_migration_context(self):
        text = _skill("map-code-smells")
        for needle in (
            "metric definitions such as cyclomatic complexity",
            "compiler/linter/static-analysis diagnostics",
            "coverage and mutation results",
            "migration or compatibility scaffolding",
            "correlated indicators",
            "coverage gap",
        ):
            self.assertIn(needle, text, needle)

    def test_responsibility_and_hierarchy_skills_cover_talk_smells(self):
        responsibility = _skill("map-object-responsibility-smells")
        for needle in (
            "lazy element",
            "alternative classes with different interfaces",
            "mutable internals",
            "read-only, immutable",
            "stringly-typed values",
            "Blank-line or whitespace groupings",
        ):
            self.assertIn(needle, responsibility, needle)
        hierarchy = _skill("map-object-hierarchy-smells")
        self.assertIn("premature generalization", hierarchy)
        self.assertIn("one implementer", hierarchy)

    def test_test_skills_cover_meaningful_and_observed_failure_guidance(self):
        reliability = _skill("map-test-reliability-smells")
        for needle in (
            "tautological, always-pass",
            "expected behavior and why it matters",
            "observed failing",
            "runtime verification is unexamined",
        ):
            self.assertIn(needle, reliability, needle)
        structure = _skill("map-test-structure-smells")
        for needle in ("unclear test name", "what is verified and why"):
            self.assertIn(needle, structure, needle)

    def test_catalog_lists_new_talk_derived_categories_and_sources(self):
        text = CATALOG.read_text(encoding="utf-8")
        for needle in (
            "High cyclomatic complexity (CCN)",
            "Complex conditional expression",
            "Manual resource management",
            "Loops / raw loops",
            "Construction separate from assignment",
            "Missing const/readonly/constexpr",
            "Weak types, implicit conversions, or unsafe casts",
            "Ignored or missing diagnostics",
            "Lazy element",
            "Alternative classes with different interfaces",
            "Unclear test name",
            "Refactoring Techniques and Strategies",
            "Identifying Common Code Smells",
            "C++ Code Smells",
            "Gilding the Rose",
            "Refactoring to Immutability",
        ):
            self.assertIn(needle, text, needle)


if __name__ == "__main__":
    unittest.main()
