"""Guards pinning the 4a review targets: requirement clauses and protected conformance."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "docs" / "design" / "requirements.md"
PROCESS = ROOT / "docs" / "design" / "process-definition.md"
CONFORMANCE = ROOT / "tests" / "sofa" / "planning_conformance.py"

# docs/design/requirements.md §4a: one needle per clause the 4a checklist names
# (aggregate, order, situation/choices/consequences/link, one action,
# owner/deadline/reminder/escalation, actor+time, multiple adapters).
CLAUSES = (
    ("aggregate", "one inbox with all open questions and approvals across projects"),
    ("order", "ordered by priority and by how much work each one blocks"),
    ("situation-choices-consequences-link",
     "the situation, the choices and their consequences, links to the work item"),
    ("one-action", "answered with one action"),
    ("owner-deadline-reminder-escalation",
     "an owner, a deadline, reminders and escalation to another operator"),
    ("actor-time", "together with who gave it and when"),
    ("multiple-adapters",
     "more than one channel (web, chat). Channels are added through adapters"),
)

# docs/design/process-definition.md: the M1 answer path the inbox fronts.
PROCESS_NEEDLES = (
    "Decisions and risk approvals are recorded as native Store gate issues and answered manually through the decisions and inbox surfaces",
    "M2 adds the agent message board (Ask the Expert) and the Workbench inbox over the same decision records",
)

# tests/sofa/planning_conformance.py decide/expiry assertions (protected
# read-only): non-owner refused, one recorded decision, denied parks, expired
# parks and notifies the operator.
CONFORMANCE_ASSERTIONS = (
    'decide(store, high, gate["id"], "approved", "not-owner", "ok")',
    'self.assertEqual(len(store.issue(high)["metadata"]["sofa"]["decisions"]), 1)',
    'self.assertEqual(store.issue(denied)["metadata"]["sofa"]["park_reason"],'
    ' "Restore not rehearsed")',
    'self.assertEqual(expired["state"], "expired")',
    'self.assertEqual(store.issue(wait)["metadata"]["sofa"]["notification"]'
    '["recipient"], "operator")',
)


def between(path: Path, start: str, end: str) -> str:
    rest = path.read_text().split(start, 1)[1]
    return rest.split(end, 1)[0]


class FourthAClausePin(unittest.TestCase):
    """C7: the documented 4a contract stays whole; dropping a clause fails here."""

    def test_each_clause_of_the_4a_inbox_contract_is_pinned(self) -> None:
        section = between(REQUIREMENTS, "### 4a. Inbox", "### 4b.")
        for clause, needle in CLAUSES:
            with self.subTest(clause=clause):
                self.assertEqual(section.count(needle), 1, clause)
        whole = PROCESS.read_text()
        for needle in PROCESS_NEEDLES:
            with self.subTest(needle=needle):
                self.assertEqual(whole.count(needle), 1, needle)


class ProtectedConformancePin(unittest.TestCase):
    """C8: the protected decide/expiry conformance stays intact and unweakened."""

    def test_the_decide_and_expiry_conformance_assertions_stay_intact(self) -> None:
        text = CONFORMANCE.read_text()
        for assertion in CONFORMANCE_ASSERTIONS:
            with self.subTest(assertion=assertion):
                self.assertEqual(text.count(assertion), 1, assertion)
