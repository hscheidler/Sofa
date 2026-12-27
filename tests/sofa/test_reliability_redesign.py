"""Sensors for the reliability redesign: failure ownership, soft reports, same-session repair,
timeout recovery, deterministic differential guard proofs and guard-only routing."""

import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from sofa import controller, failure, runner
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.implement import Worker
from sofa.runner import result, validate_report
from diwan import Ledger, PROJECT_ACTOR

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)


class FakeStore:
    def __init__(self, row=None):
        self.row = row or {"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []}
        self.calls = []

    def issue(self, item):
        return dict(self.row, id=item)

    def update(self, item, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        self.calls.append({"item": item, "add": sorted(add), "remove": sorted(remove),
                           "set": set or {}, "metadata": metadata})
        return {"id": item}


def worker(store=None, repo="."):
    w = Worker(repo, repo, store or FakeStore(), None, OP, {}, {}, {}, "stamp", "step.jsonl", None)
    w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
        {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
    return w


def task(next_step="check-build"):
    return {"id": "sofa-1", "title": "T", "description": "D",
            "labels": ["sofa:q-ready-for-implementation", "sofa:next-" + next_step],
            "metadata": {"sofa": {"next_step": next_step, "done_criteria": [{"id": "C1"}],
                                  "assessment": {"change_risk": "low"}}}}


class FailureTaxonomyTests(unittest.TestCase):
    def test_taxonomy_distinguishes_provider_timeout_output_and_work(self):
        cases = {
            "gateway rate-limited the request (HTTP 429); no inference": failure.PROVIDER_PRE_INFERENCE,
            "gateway upstream error: HTTP 502": failure.PROVIDER_PRE_INFERENCE,
            "gateway refused the request before inference: HTTP 404": failure.PROVIDER_CONFIGURATION,
            "deployment authorization refused: HTTP 401": failure.PROVIDER_CONFIGURATION,
            "provider credit exhausted (HTTP 402); no inference": failure.PROVIDER_BUDGET,
            "TimeoutError: timed out waiting for the provider": failure.PROVIDER_TIMEOUT,
            "Sofa step interrupted: deadline exceeded": failure.PROVIDER_TIMEOUT,
            "Refused: Your last reply was not one JSON object": failure.OUTPUT_CONTRACT,
            "ValueError: incomplete handover: expected an object": failure.OUTPUT_CONTRACT,
            "check-build failed: lint reported an unused import": failure.WORK_CONTRACT,
            "verify-done failed: C1 fail: missing assertion": failure.WORK_CONTRACT,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(failure.classify(text), expected)
        self.assertEqual(failure.classify(None), "interrupted")

    def test_only_work_contract_charges_the_item_budget(self):
        for cls in failure.FAILURE_CLASSES:
            if cls in ("work_contract", "interrupted"):
                continue
            self.assertIn(cls, failure.NON_WORK_CLASSES)
        self.assertTrue(failure.charges_item_budget("check-build failed: assertion"))
        self.assertFalse(failure.charges_item_budget("HTTP 429 too many requests"))
        self.assertFalse(failure.charges_item_budget("provider credit exhausted (HTTP 402)"))
        self.assertFalse(failure.charges_item_budget("Refused: provider did not finish the answer"))

    def test_configuration_and_budget_are_provider_faults(self):
        self.assertTrue(failure.is_provider_fault("HTTP 404 model not found"))
        self.assertTrue(failure.is_provider_fault("HTTP 402 provider credit exhausted"))
        self.assertFalse(failure.is_provider_fault("HTTP 429 rate limit"))
        self.assertFalse(failure.is_provider_fault("HTTP 502 bad gateway"))
        forge = ("Refused: git -c exited 1: remote: Forgejo: Quota exceeded\n"
                 " ! [remote rejected] sofa/task-x -> sofa/task-x (pre-receive hook declined)")
        self.assertEqual(failure.classify(forge), failure.PROVIDER_PRE_INFERENCE)
        self.assertFalse(failure.is_provider_fault(forge))


class SoftOutputContractTests(unittest.TestCase):
    def test_report_blocks_are_soft_normalized(self):
        value = {}
        validate_report(value)
        self.assertEqual(value["handover"]["next"], "none")
        self.assertEqual(value["retrospective"]["cheaper"], "unsure")
        value = {"handover": None, "retrospective": {"notes": ["a", "b"], "cheaper": "YES"}}
        validate_report(value)
        self.assertEqual(value["handover"]["done"], "none")
        self.assertEqual(value["retrospective"]["notes"], "a\nb")
        self.assertEqual(value["retrospective"]["cheaper"], "unsure")
        # Planning result no longer refuses a missing handover block.
        out = result(json.dumps({"decision": "unique", "evidence": "x"}), {"step": "dedupe"})
        self.assertEqual(out["handover"]["next"], "none")
        self.assertEqual(out["retrospective"]["cheaper"], "unsure")

    def test_protect_contract_asks_for_optional_not_exact_mutation(self):
        text = DELIVERY_CONTRACTS["protect-tests"]
        self.assertIn("differential proof", text)
        self.assertIn("optional", text)
        self.assertNotIn("old is an exact preimage", text)


class SameSessionRepairTests(unittest.TestCase):
    def test_missing_load_bearing_information_is_requested_again_in_session(self):
        import sofa.implement as impl
        w = worker()
        w.p["steps"] = {"verify-done": {"cost": w.bands[0]["name"]}}
        prompts = []

        class Gateway:
            def __init__(self, *a, **k):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **k):
                prompts.append(messages)
                if len(prompts) == 1:
                    reply = {"integrity": "sensors-intact", "criteria": []}
                else:
                    reply = {"integrity": "sensors-intact",
                             "criteria": [{"id": "C1", "verdict": "pass", "evidence": "checked"}]}
                return "r", route, 1, 1, [{"finish_reason": "stop",
                                            "message": {"role": "assistant", "content": json.dumps(reply)}}]

        class LedgerStub:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, *a):
                return "req-%d" % len(prompts)

            def settle(self, *a):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, *a):
                pass

        w.ledger = LedgerStub()
        t = {"id": "sofa-1", "priority": 0,
             "metadata": {"sofa": {"done_criteria": [{"id": "C1"}]}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "verify", "step": "verify-done", "delivery": True}):
            out, _ = w.model_turn(t, "verify-done", {})
        self.assertEqual(len(prompts), 2)
        self.assertIn("criteria", prompts[1][-1]["content"])
        self.assertEqual(out["criteria"][0]["verdict"], "pass")


class TimeoutAndProviderControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.ledger = Ledger.create(self.repo / "ledger.db", 1, 1)

    def _fake_recover(self, error=None, reason="Sofa step exited 1"):
        log = self.repo / "step.jsonl"
        if error:
            log.write_text(json.dumps({"event": "worker.error", "error": error}) + "\n", encoding="utf-8")
        fake = FakeStore()
        name = "implement.check-build"
        with (mock.patch("sofa.controller.state_dir", return_value=self.repo),
              mock.patch("sofa.controller.ledger_path", return_value=self.repo / "ledger.db"),
              mock.patch("sofa.controller.activity"),
              mock.patch("sofa.controller._store", lambda repo: fake)):
            outcome = controller.recover_planning_attempt(
                self.repo, {}, {name: {"queue": "fixture"}}, active=("sofa-1", name),
                reason=reason, step_log=str(log))
        return outcome, fake

    def test_deadline_timeout_defers_without_charging_retry_or_holding(self):
        name = "implement.check-build"
        outcome, fake = self._fake_recover(
            error="Refused: task failed for work", reason="Sofa step interrupted: deadline exceeded")
        # The controller's timeout wording takes precedence when the transcript is absent/work-looking only
        # if no timeout evidence: use a real no-transcript deadline run.
        log = self.repo / "empty-step.jsonl"
        log.write_text("", encoding="utf-8")
        fake = FakeStore()
        with (mock.patch("sofa.controller.state_dir", return_value=self.repo),
              mock.patch("sofa.controller.ledger_path", return_value=self.repo / "ledger.db"),
              mock.patch("sofa.controller.activity"),
              mock.patch("sofa.controller._store", lambda repo: fake)):
            outcome = controller.recover_planning_attempt(
                self.repo, {}, {name: {"queue": "fixture"}}, active=("sofa-1", name),
                reason="Sofa step interrupted: deadline exceeded", step_log=str(log))
        self.assertEqual(outcome[0], "step.deferred")
        update, = fake.calls
        self.assertEqual(update["add"], ["sofa:deferred:" + name + ":1"])
        self.assertFalse(any(l.startswith("sofa:retry:") for l in update["add"]))
        self.assertIn("no retry charged", update["set"]["notes"])
        self.assertFalse(any("failed-work" in l for l in update["add"]))

    def test_provider_configuration_fault_fails_fast_without_retry_and_pauses(self):
        outcome, fake = self._fake_recover(
            error="NotDispatched: gateway refused the request before inference: HTTP 404")
        self.assertEqual(outcome[0], "step.provider_fault")
        update, = fake.calls
        self.assertFalse(any(l.startswith("sofa:retry:") for l in update["add"]))
        self.assertIn("Provider fault (provider_configuration)", update["set"]["notes"])
        # The controller pauses the ledger and raises an alarm rather than retrying per item.
        events = []
        ctl = controller.Controller.__new__(controller.Controller)
        ctl.repo = self.repo
        ctl.unavailable = {}
        ctl.lock = threading.Lock()
        with mock.patch("sofa.controller.activity", lambda event, **kw: events.append((event, kw))), \
                mock.patch("sofa.controller.ledger_path", lambda repo: self.repo / "ledger.db"):
            ctl.provider_fault("model-a", "gateway refused the request before inference: HTTP 404")
        self.assertTrue(self.ledger.paused_reason().startswith("provider configuration"))
        self.assertIn("provider.fault", [e for e, _ in events])
        self.assertIn("alarm.raised", [e for e, _ in events])

    def test_provider_budget_fault_pauses_with_budget_reason(self):
        events = []
        ctl = controller.Controller.__new__(controller.Controller)
        ctl.repo = self.repo
        ctl.unavailable = {}
        ctl.lock = threading.Lock()
        with mock.patch("sofa.controller.activity", lambda event, **kw: events.append((event, kw))), \
                mock.patch("sofa.controller.ledger_path", lambda repo: self.repo / "ledger.db"):
            ctl.provider_fault("model-a", "provider credit exhausted (HTTP 402); no inference")
        self.assertEqual(self.ledger.paused_reason(), "provider budget-exhausted")
        self.assertTrue(any(e == "alarm.raised" and kw.get("kind") == "provider_budget"
                            for e, kw in events))

    def test_prior_logged_session_is_reused_for_interrupted_model_work(self):
        state = self.repo / "state"
        (state / "home-prior-0").mkdir(parents=True)
        rows = [{"id": "prior", "pin": json.dumps({"session": "ses_prior"}),
                 "error_class": failure.PROVIDER_TIMEOUT}]

        class Ctx:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, *a):
                return self

            def fetchall(self):
                return rows

        class StubLedger:
            def transaction(self):
                return Ctx()

        pin = {"item": "sofa-1", "step": "classify"}
        got = runner._prior_model_session(StubLedger(), state, pin, "new-run", 0)
        self.assertEqual(got, ("ses_prior", state / "home-prior-0", "prior"))
        # A prior work-contract correction is not resumed as provider context.
        rows[0]["error_class"] = failure.WORK_CONTRACT
        self.assertIsNone(runner._prior_model_session(StubLedger(), state, pin, "new-run", 0))


class DifferentialGuardProofTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@t")
        (self.repo / "src").mkdir()
        (self.repo / "tests").mkdir()
        (self.repo / "tests/__init__.py").write_text("", encoding="utf-8")
        (self.repo / "src/app.py").write_text("def value():\n    return 1\n", encoding="utf-8")
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD")
        (self.repo / "tests/test_guard.py").write_text(
            "import sys, unittest\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
            "from app import value\n\n"
            "class GuardTests(unittest.TestCase):\n"
            "    def test_value(self):\n        self.assertEqual(value(), 2)\n"
            "    def test_always_green(self):\n        self.assertTrue(True)\n", encoding="utf-8")
        self.commit("test: Guard regression sensor")
        self.protection_head = self.git("rev-parse", "HEAD")
        (self.repo / "src/app.py").write_text("def value():\n    return 2\n", encoding="utf-8")
        self.commit("feat: change value")
        self.head = self.git("rev-parse", "HEAD")
        self.w = worker(repo=self.repo)
        self.w.p["project_checks"]["sofa"]["commands"] = [{
            "name": "unit-tests", "expect": "full-unfiltered-suite-passed",
            "cmd": f'"{sys.executable}" -m unittest discover -s tests -t . -p "test_*.py"'}]

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True).strip()

    def commit(self, message):
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", message], check=True)

    def state(self, guard):
        return {"done_criteria": [{"id": "C1"}],
                "impl": {"base": self.base, "protection_head": self.protection_head,
                         "guards": [dict({"criterion": "C1"}, **guard)]}}

    def test_differential_proof_without_any_mutation(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_value",
                        "path": "tests/test_guard.py"})
        proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0]["proof"], "pass")
        self.assertEqual(proofs[0]["method"], "differential")
        self.assertEqual(proofs[0]["head"], self.head)

    def test_stale_textual_mutation_falls_back_to_differential(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_value",
                        "path": "tests/test_guard.py",
                        "mutation": {"path": "src/app.py", "old": "STALE PREIMAGE", "new": "x"}})
        proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual([p["proof"] for p in proofs], ["pass"])
        self.assertEqual(proofs[0]["method"], "differential")

    def test_optional_mutation_is_used_only_as_fast_path(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_value",
                        "path": "tests/test_guard.py",
                        "mutation": {"path": "src/app.py", "old": "    return 2\n",
                                     "new": "    return 1\n"}})
        proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual(proofs[0]["proof"], "pass")
        self.assertEqual(proofs[0]["method"], "mutation")

    def test_guard_green_after_revert_is_not_proof(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_always_green",
                        "path": "tests/test_guard.py"})
        proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual(proofs[0]["proof"], "weak")
        self.assertIn("not on the guard's own case", proofs[0]["detail"])

    def test_weak_detail_says_check_the_guard_reaches_its_assertion(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_always_green",
                        "path": "tests/test_guard.py"})
        proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual(proofs[0]["proof"], "weak")
        self.assertIn("not on the guard's own case", proofs[0]["detail"])
        self.assertIn("check the guard reaches its assertion", proofs[0]["detail"])
        self.assertIn("the guard test itself may be broken", proofs[0]["detail"])

    def test_green_on_revert_detail_stays_distinct_from_weak_guidance(self):
        m = self.state({"case": "tests.test_guard.GuardTests.test_always_green",
                        "path": "tests/test_guard.py"})
        with mock.patch("sofa.checks.run",
                        return_value={"passed": True, "checks": [{"name": "unit-tests"}]}):
            proofs = self.w.prove_guards(self.repo, m)
        self.assertEqual(proofs[0]["proof"], "fail")
        self.assertIn("stayed green with the implementation reverted", proofs[0]["detail"])
        self.assertNotIn("check the guard reaches its assertion", proofs[0]["detail"])


class GuardOnlyRoutingTests(unittest.TestCase):
    def _worker(self):
        store = FakeStore()
        w = worker(store)
        w.git = lambda tree, *a: "f" * 40
        w.tree_exists = lambda m: True
        w.tree_of = lambda m: Path(m["impl"]["tree"])
        w.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        return w, store

    def test_guard_only_failures_do_not_consume_corrections_and_gate_when_stuck(self):
        w, store = self._worker()
        w.prove_guards = lambda tree, m, rejected=None: [
            {"criterion": "C1", "case": "tests.t.Guard.test_c1", "path": "tests/t.py",
             "proof": "weak", "detail": "suite failed but not on guard case"}]
        t = task("check-build")
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tree:
            m["impl"] = {"tree": tree, "guards": [{"criterion": "C1", "case": "tests.t.Guard.test_c1",
                                                     "path": "tests/t.py"}]}
            self.assertEqual(w.advance(t), "protect-tests")
            self.assertEqual(m["impl"].get("corrections", 0), 0)
            self.assertNotIn("sofa:q-failed-work", store.calls[-1]["add"])
            # Same failure state again: no progress -> referee first, never failed-work.
            t["labels"] = ["sofa:q-ready-for-implementation", "sofa:next-check-build"]
            m["next_step"] = "check-build"
            self.assertEqual(w.advance(t), "referee")
            self.assertEqual(m["next_step"], "referee")
            self.assertIn("sofa:next-referee", store.calls[-1]["add"])
            self.assertNotIn("sofa:q-failed-work", store.calls[-1]["add"])
            self.assertNotIn("park_reason", m)
            self.assertEqual(m["impl"].get("corrections", 0), 0)
            # The same stalled guard question repeated escalates process review, never a task gate.
            self.assertIsNone(w.repair_guard(t, m, m["impl"]["last_correction"], nxt="protect-tests"))
            self.assertIn("process_review", m["impl"])
            self.assertNotIn("decision", m)

    def test_changed_failure_state_continues_guard_repair_without_fixed_budget(self):
        w, _store = self._worker()
        t = task("check-build")
        m = t["metadata"]["sofa"]
        self.assertEqual(w.repair_guard(t, m, "guard A failed", nxt="protect-tests"), "protect-tests")
        self.assertEqual(w.repair_guard(t, m, "guard B failed", nxt="protect-tests"), "protect-tests")
        self.assertNotIn("corrections", m["impl"])
        self.assertEqual(m["impl"]["corrections"] if "corrections" in m["impl"] else 0, 0)

    def test_guard_state_progress_with_same_failure_message_continues_until_state_repeats(self):
        w, _store = self._worker()
        t = task("check-build")
        m = t["metadata"]["sofa"]
        m["impl"] = {"guards": [{"criterion": "A9", "case": "tests.t.Guard.test_a9"}]}
        self.assertEqual(w.repair_guard(t, m, "guard A9 failed", nxt="protect-tests"), "protect-tests")
        # protect-tests changed the guard declaration state; the same failure text is progress now.
        m["impl"]["guards"] = [{"criterion": "A9", "case": "tests.t.Guard.test_a9",
                                "mutation": {"path": "docs/x.md", "old": "x", "new": "y"}}]
        self.assertEqual(w.repair_guard(t, m, "guard A9 failed", nxt="protect-tests"), "protect-tests")
        # No state change since the last repair: repeated state goes to the referee first.
        self.assertEqual(w.repair_guard(t, m, "guard A9 failed", nxt="protect-tests"), "referee")
        # Asking the same referee question again without progress escalates process review.
        self.assertIsNone(w.repair_guard(t, m, "guard A9 failed", nxt="protect-tests"))
        self.assertIn("process_review", m["impl"])

    def test_verify_done_guard_gap_routes_gate_on_repeat_not_failed_work(self):
        w = worker(FakeStore())
        t = task("verify-done")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "C1"}]
        m["impl"] = {"guard_proofs": [], "guard_rejections": []}
        w.test_integrity = lambda tree, boundary, head, declared=(): "sensors-intact"
        out = {"integrity": "sensors-intact", "criteria": [{"id": "C1", "verdict": "pass", "evidence": "ok"}]}
        self.assertEqual(w.apply_model_step(t, m, "verify-done", out, None), "protect-tests")
        self.assertEqual(m["impl"].get("corrections", 0), 0)
        self.assertEqual(w.apply_model_step(t, m, "verify-done", out, None), "referee")
        self.assertIsNone(w.apply_model_step(t, m, "verify-done", out, None))
        self.assertIn("process_review", m["impl"])
        self.assertIn("process review requested", m["park_reason"])


if __name__ == "__main__":
    unittest.main()
