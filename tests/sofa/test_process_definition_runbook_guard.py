"""Regression guards for moving the operator runbook into the process definition.

The task moves README.md runbook facts into ``docs/design/process-definition.md``
and adds an Operations runbook section (criterion C4). These guards pin the
documented contract — the task description's carried-fact list and its C4
token criterion — never the wording the change happens to produce: the moved
fact tokens must exist under docs/design/, and root README.md keeps its
runbook until the later step that owns removing it. config/process/README.md
is already guarded by test_process_readme_planning_order_guard; the
concurrency knob table in process-definition.md is already guarded by
test_concurrency_knob_doc_guard.
"""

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

    def test_root_readme_keeps_the_runbook_until_the_later_readme_cleanup(self) -> None:
        text = readme_text()
        for section in (
            "## Use it in Chufu",
            "## Watch the controller and model conversations",
            "## Where files live",
            "### Pool models for initial classification",
            "### Daily free budgets",
            "## Install from source",
        ):
            self.assertIn(section, text)
        self.assertIn("daily_requests", process_definition_text())


if __name__ == "__main__":
    unittest.main()
