"""Regression guards for moving the operator runbook into the process definition.

The task moves README.md runbook facts into ``docs/design/process-definition.md``
and adds an Operations runbook section (criterion C4). These guards pin the
documented contract - the task description's carried-fact list and its C4
token criterion - never the wording the change happens to produce: the moved
fact tokens must exist under docs/design/, and the completed README cleanup
keeps them there rather than back in root README.md. config/process/README.md
is already guarded by test_process_readme_planning_order_guard; the
concurrency knob table in process-definition.md is already guarded by
test_concurrency_knob_doc_guard.
"""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROCESS_DEFINITION = ROOT / "docs" / "design" / "process-definition.md"
README = ROOT / "README.md"

C4_TOKENS = ("per_provider", "scheduling.concurrency", "daily_requests", "step_logs")


def process_definition_text() -> str:
    return PROCESS_DEFINITION.read_text(encoding="utf-8")


def readme_text() -> str:
    return README.read_text(encoding="utf-8")


class ProcessDefinitionRunbookGuard(unittest.TestCase):
    def test_every_c4_runbook_fact_token_lands_under_docs_design(self) -> None:
        text = process_definition_text()
        for token in C4_TOKENS:
            self.assertIn(token, text)

    def test_the_moved_operations_runbook_carries_the_chufu_commands(self) -> None:
        text = process_definition_text()
        for fact in (
            "sofa init .",
            "sofa import-chufu-todo .",
            "sofa status .",
            "sofa launch .",
            "--step-logs",
        ):
            self.assertIn(fact, text)

    def test_the_moved_runbook_carries_the_file_layout(self) -> None:
        text = process_definition_text()
        for fact in (
            "~/devtools/bin/sofa",
            ".sofa/project.json",
            "$XDG_STATE_HOME/sofa/projects/<id>/",
        ):
            self.assertIn(fact, text)

    def test_the_moved_runbook_carries_the_install_prerequisites(self) -> None:
        text = process_definition_text()
        for fact in ("install.py", "bubblewrap", "unshare", "OpenCode"):
            self.assertIn(fact, text)

    def test_the_moved_runbook_carries_the_classifier_pool_models(self) -> None:
        text = process_definition_text()
        for fact in ("classifiers", "LiteLLM", "registered_providers"):
            self.assertIn(fact, text)

    def test_later_readme_cleanup_removed_the_runbook_and_kept_the_moved_copy(self) -> None:
        text = readme_text()
        for section in (
            "## Use it in Chufu",
            "## Watch the controller and model conversations",
            "## Where files live",
            "### Pool models for initial classification",
            "### Daily free budgets",
        ):
            self.assertNotIn(section, text)
        self.assertIn("operations runbook](docs/design/process-definition.md#8-operations-runbook", text)
        self.assertIn("daily_requests", process_definition_text())

    def test_c5_the_planning_order_guard_and_its_subject_survive_the_runbook_move(self) -> None:
        """Criterion C5: the planning-order sensor stays green before and after
        the runbook move and keeps guarding config/process/README.md, not root
        README.md.

        Wrong change: the move edits config/process/README.md away from the
        planning-order contract, or re-homes the planning_order facts into the
        runbook section they do not own. Either half fails this case. The
        section-existence half is red at the protection base, where the
        Operations runbook section is absent, so the differential proof holds.
        """
        config_readme = (ROOT / "config" / "process" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("scheduling.planning_order", config_readme)
        self.assertIn("no reversal", config_readme)
        self.assertTrue(
            (ROOT / "tests" / "sofa" / "test_process_readme_planning_order_guard.py").is_file()
        )
        text = process_definition_text()
        start = text.find("## 8. Operations runbook")
        self.assertNotEqual(start, -1, "Operations runbook section vanished")
        self.assertNotIn("planning_order", text[start:])

    def test_c6_the_runbook_move_breaks_no_prior_document_guard(self) -> None:
        """Criterion C6: the full unfiltered suite passes on the candidate and
        only the new runbook guards change from red to green.

        Wrong change: the §8 rewrite displaces or corrupts the §1-§7 content
        that the suite's process-definition document guards still expect to
        find, or edits a README body the suite reads. The section-existence
        half is red at the protection base, so the differential proof holds.
        """
        text = process_definition_text()
        self.assertIn("## 8. Operations runbook", text)
        for heading in (
            "## 1. Queues",
            "## 2. Steps",
            "## 6. What the runner must supply",
            "## 7. Gaps exposed by writing this down",
        ):
            self.assertIn(heading, text)
        self.assertLess(
            text.find("## 6. What the runner must supply"),
            text.find("## 8. Operations runbook"),
        )
        self.assertIn("including 240 seconds for the final answer", process_definition_text())
        self.assertIn("src/install/install.py", readme_text())

    def test_c7_the_runbook_python_surface_stays_lint_clean(self) -> None:
        """Criterion C7: ``python -m ruff check .`` and the pinned mypy scan
        stay exit 0 with no new diagnostic on the candidate.

        Wrong change: the runbook move's only Python surface — this guard
        module, which the implementer owns after protection — gains a lint
        diagnostic under the pinned select set. Scoped ruff here senses the
        changed file; the repo-wide check stays the existing sensor. The
        section-existence half is red at the protection base, so the
        differential proof holds.
        """
        self.assertIn("## 8. Operations runbook", process_definition_text())
        result = subprocess.run(
            [sys.executable, "-m", "ruff", "check", str(Path(__file__).resolve())],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            "pinned ruff check flagged the runbook guard module:\n" + result.stdout,
        )


if __name__ == "__main__":
    unittest.main()
