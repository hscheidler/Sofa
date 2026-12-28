"""Structured operator briefs on human gates and their Inbox presentation."""

import tempfile
import unittest
from pathlib import Path

from diwan import Refused
from sofa import dashboard
from sofa.decisions import open_decision, validate_gate_details
from sofa.implement import Worker, validate_model_output
from sofa.planning import persist
from sofa.storage import Store
from tests.sofa.test_dashboard_m3 import _snapshot

OWNER = "operator"
POLICY = {"owner": OWNER, "gate_seconds": 3600}

DETAILS = {
    "problem": "Two repository rules disagree about whether a routing cap may equal the declared rate.",
    "decision": "Choose which pricing rule governs the catalog.",
    "consequences": "Keeping equality preserves the current reserve cap; strict headroom adds routing margin "
                    "but changes the operator-confirmed prices and tests.",
    "options": [
        {"label": "Keep full-reservation equality",
         "answer": "Keep cap == rate and limit the strict invariant",
         "consequence": "Preserves the confirmed route prices and unblocks drift reporting."},
        {"label": "Adopt strict headroom",
         "answer": "Raise the deepseek cap above the rate and update criteria",
         "consequence": "Adds routing margin but changes catalog policy and needs new numbers."},
    ],
    "alternatives": "Splitting the drift reporting task from the catalog policy work is also possible.",
}

OPEN_DETAILS = {
    "problem": "The review path has no production byte cap; oversized contexts time out.",
    "decision": "Give a positive cap in bytes and say what an unset value means.",
    "consequences": "A low cap blocks healthy reviews; a high cap lets timeouts through.",
    "options": [],
    "alternatives": "No fixed options exist because the byte value is deployment-specific; answer in text.",
}


class GateDetailValidationTests(unittest.TestCase):
    def test_validate_requires_problem_decision_consequences_and_options_or_alternatives(self):
        clean = validate_gate_details(DETAILS)
        self.assertEqual(clean["problem"], DETAILS["problem"])
        self.assertEqual(clean["options"][0]["answer"], DETAILS["options"][0]["answer"])
        for missing in ("problem", "decision", "consequences"):
            bad = {key: value for key, value in DETAILS.items() if key != missing}
            with self.assertRaises(Refused):
                validate_gate_details(bad)
        no_choice = dict(DETAILS, options=[], alternatives="")
        with self.assertRaisesRegex(Refused, "options or explain why there are no alternatives"):
            validate_gate_details(no_choice)
        bad_option = dict(DETAILS, options=[{"label": "Only label"}])
        with self.assertRaises(Refused):
            validate_gate_details(bad_option)

    def test_open_decision_persists_details_on_waiter_and_gate_and_clears_on_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            item = store.create(title="Pricing conflict", issue_type="task", metadata={"sofa": {}})
            open_decision(store, item, "run-1", "Choose a policy", POLICY,
                          "ready-for-implementation", "implement", details=DETAILS)
            persist(store, item, add=["sofa:waiting"])
            d = store.issue(item["id"])["metadata"]["sofa"]["decision"]
            for key in ("problem", "decision", "consequences", "alternatives"):
                self.assertEqual(d[key], DETAILS[key])
            self.assertEqual(d["options"], DETAILS["options"])
            gate = store.issue(d["id"])
            self.assertEqual(gate["metadata"]["sofa"]["options"], DETAILS["options"])
            again = store.issue(item["id"])
            open_decision(store, again, "run-1", "Choose a policy", POLICY,
                          "ready-for-implementation", "implement", details=OPEN_DETAILS)
            persist(store, again, add=["sofa:waiting"])
            after = store.issue(item["id"])["metadata"]["sofa"]["decision"]
            self.assertEqual(after["options"], [])
            self.assertIn("No fixed options", after["alternatives"])

    def test_referee_park_requires_and_stores_the_structured_brief(self):
        task = {"id": "sofa-1", "metadata": {"sofa": {"impl": {}}}}
        good = {"decision": "park", "root_cause": "requirements conflict",
                "allowed_paths": [], "instruction": "operator chooses policy",
                "operator_gate": DETAILS}
        self.assertIsNone(validate_model_output("referee", good, task, {}))
        missing = {key: value for key, value in good.items() if key != "operator_gate"}
        with self.assertRaisesRegex(ValueError, "park needs operator_gate"):
            validate_model_output("referee", missing, task, {})
        wrong = dict(good, decision="retry")
        with self.assertRaisesRegex(ValueError, "only valid when decision is park"):
            validate_model_output("referee", wrong, task, {})

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            created = store.create(title="Task title", issue_type="task", metadata={"sofa": {}})
            work = Worker.__new__(Worker)
            work.repo, work.state = Path(tmp), Path(tmp)
            work.store, work.ledger = store, None
            work.op, work.p, work.files, work.versions = {}, {}, {}, {}
            work.stamp, work.path = "stamp", Path("step.jsonl")
            work.log = lambda *a, **k: None
            work.bands, work.risk, work.severity = [], {}, {}
            item = store.issue(created["id"])
            m = item["metadata"]["sofa"]
            m["impl"] = {"referee_request": {"kind": "unprotected_criteria", "reason": "blocked",
                                             "resume": "protect-tests", "round": 1},
                         "referee_rounds": 1}
            self.assertEqual(work.apply_model_step(item, m, "referee", good, None), "human-gate")
            self.assertEqual(m["decision"]["decision"], DETAILS["decision"])
            self.assertEqual(m["decision"]["question"], DETAILS["decision"])
            self.assertEqual(m["decision"]["problem"], DETAILS["problem"])
            self.assertEqual(m["decision"]["options"], DETAILS["options"])


class InboxPresentationTests(unittest.TestCase):
    def _issue(self, details):
        return {
            "id": "sofa-decide", "title": "Task title", "status": "open",
            "description": "Observed: old implementation detail.",
            "labels": ["sofa:waiting"],
            "metadata": {"sofa": {
                "next_step": "human-gate",
                "decision": {
                    "id": "gate-1", "state": "waiting", "owner": OWNER,
                    "question": "Raw referee question",
                    "deadline": "2099-01-01T00:00:00+00:00", "resume": "protect-tests",
                    "recommendation": "Choose one policy.",
                    "recommendation_reason": "The repository requirements conflict.",
                    "recommendation_source": "assessment",
                    **details,
                },
            }},
        }

    def test_inbox_renders_problem_decision_consequences_and_multiple_choice_options(self):
        row = dashboard._decision_rows([self._issue(DETAILS)])[0]
        self.assertEqual(row["problem"], DETAILS["problem"])
        self.assertEqual(row["decision_needed"], DETAILS["decision"])
        self.assertEqual(row["consequences"], DETAILS["consequences"])
        self.assertEqual(row["options"], DETAILS["options"])
        html = dashboard._html(_snapshot(decisions=[row]), "inbox",
                               csrf_token="tok").decode("utf-8")
        for text in ("Problem to solve", DETAILS["problem"],
                     "Question / decision needed", DETAILS["decision"],
                     "Consequences", DETAILS["consequences"],
                     "Choices", DETAILS["options"][0]["label"], DETAILS["options"][0]["consequence"],
                     "Alternatives considered", DETAILS["alternatives"],
                     '<select name="answer" required>', "Keep cap == rate and limit the strict invariant",
                     "Approve", "Deny"):
            self.assertIn(text, html)
        self.assertNotIn("old implementation detail.", html)

    def test_inbox_renders_open_question_with_explanation_of_no_fixed_options(self):
        row = dashboard._decision_rows([self._issue(OPEN_DETAILS)])[0]
        html = dashboard._html(_snapshot(decisions=[row]), "inbox",
                               csrf_token="tok").decode("utf-8")
        self.assertIn("Why this is open-ended", html)
        self.assertIn(OPEN_DETAILS["alternatives"], html)
        self.assertIn('<input name="answer" required>', html)
        self.assertNotIn('<select name="answer"', html)


if __name__ == "__main__":
    unittest.main()
