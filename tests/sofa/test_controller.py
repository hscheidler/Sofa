"""Controller launch reconcile for stale decision/native-gate pairs."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa import controller
from sofa.decisions import open_decision
from sofa.planning import persist
from sofa.storage import Store

POLICY = {"owner": "operator", "gate_seconds": 3600}


class LaunchDecisionReconcileTest(unittest.TestCase):
    def test_stale_waiting_waiter_is_superseded_and_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "define-done"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
            events = []
            with patch("sofa.activity.activity", lambda *a, **k: None), \
                    patch.object(controller, "_store", lambda repo: store), \
                    patch.object(controller, "activity",
                                 lambda event, **fields: events.append(dict(event=event, **fields))):
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 1)
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 0)
            after = store.issue(created["id"])
            self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "superseded")
            self.assertEqual(store.issue(gate)["status"], "closed")
            self.assertNotIn("sofa:waiting", after["labels"])
            self.assertEqual(len(events), 1)
            self.assertEqual((events[0]["waiter"], events[0]["gate"]), (created["id"], gate))

    def test_conforming_human_gate_pair_is_left_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "human-gate"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
            with patch.object(controller, "_store", lambda repo: store):
                self.assertEqual(controller.reconcile_decisions(Path(tmp)), 0)
            self.assertEqual(store.issue(gate)["status"], "open")
            self.assertEqual(store.issue(created["id"])["metadata"]["sofa"]["decision"]["state"],
                             "waiting")

    def launch_with(self, store, root, waiter):
        events, progress_lines, stages = [], [], []

        class FakeLedger:
            def __init__(self, *_args, **_kwargs):
                pass

            def clear_unreconciled_pause(self):
                return False

            def paused_reason(self):
                return None

        class FakeLog:
            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def write(self, _data):
                return 0

            def flush(self):
                pass

        class FakeSocket:
            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def bind(self, _address):
                pass

        class FakeSocketModule:
            AF_UNIX = 1

            @staticmethod
            def socket(_family):
                return FakeSocket()

        def note(message):
            progress_lines.append(message)
            stages.append(("progress", message))

        def fake_diagnostics(repo, env, profile, current, *, prepared=None, progress=lambda _m: None):
            state = store.issue(waiter)["metadata"]["sofa"]["decision"]["state"]
            stages.append(("diagnostics", state))
            return {"health": {}}

        def fake_start(*_args, **_kwargs):
            state = store.issue(waiter)["metadata"]["sofa"]["decision"]["state"]
            stages.append(("dispatch", state))
            return {"pid": 4242, "state": "running"}

        with patch.object(controller, "workflow", lambda *_a, **_k: {}), \
                patch.object(controller, "state_dir", lambda repo: Path(repo) / ".sofa"), \
                patch.object(controller, "log_path", lambda path, _flag: Path(path)), \
                patch.object(controller, "request", lambda *_a, **_k: None), \
                patch.object(controller, "prepare_step_logs", lambda _folder: None), \
                patch.object(controller, "controller_log", lambda _path: FakeLog()), \
                patch.object(controller, "socket", FakeSocketModule), \
                patch.object(controller, "startup_banner", lambda *_a, **_k: None), \
                patch.object(controller, "project_store", lambda *_a, **_k: None), \
                patch.object(controller, "reconcile_at_launch", lambda *_a, **_k: None), \
                patch.object(controller, "recover_planning_attempt", lambda *_a, **_k: None), \
                patch.object(controller, "ledger_path", lambda repo: Path(repo) / "ledger.db"), \
                patch.object(controller, "Ledger", FakeLedger), \
                patch.object(controller, "reconcile_cursors", lambda *_a, **_k: 0), \
                patch.object(controller, "diagnostics", fake_diagnostics), \
                patch.object(controller, "command", lambda *_a, **_k: None), \
                patch.object(controller, "start_controller", fake_start), \
                patch.object(controller, "_store", lambda _repo: store), \
                patch("sofa.activity.activity", lambda *_a, **_k: None), \
                patch.object(controller, "activity",
                             lambda event, **fields: events.append(dict(event=event, **fields))):
            result = controller.launch(root, {}, root / "profile.json", None, None, note)
        return result, events, progress_lines, stages

    def test_launch_reconciles_stale_pair_before_diagnostics_and_records_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = Store(root)
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "define-done"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]

            result, events, progress_lines, stages = self.launch_with(store, root, created["id"])

            self.assertEqual(result["pid"], 4242)
            after = store.issue(created["id"])
            self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "superseded")
            closed_gate = store.issue(gate)
            self.assertEqual(closed_gate["status"], "closed")
            reason = str(closed_gate.get("close_reason") or "")
            self.assertIn(created["id"], reason)
            self.assertIn(gate, reason)
            self.assertNotIn("sofa:waiting", after["labels"])
            self.assertTrue(any(e["event"] == "decision.reconciled"
                                and e.get("waiter") == created["id"] and e.get("gate") == gate
                                for e in events), events)
            message = "Reconciled 1 stale decision/gate pair(s)"
            self.assertIn(message, progress_lines)
            self.assertLess(stages.index(("progress", message)),
                            stages.index(("diagnostics", "superseded")))
            self.assertLess(stages.index(("diagnostics", "superseded")),
                            stages.index(("dispatch", "superseded")))

    def test_launch_leaves_conforming_human_gate_pair_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = Store(root)
            created = store.create(title="Gated task", issue_type="task", metadata={"sofa": {}})
            item = store.issue(created["id"])
            open_decision(store, item, "run-1", "Approve?", POLICY, "internal-issues", "worktree")
            item["metadata"]["sofa"]["next_step"] = "human-gate"
            persist(store, item, add=["sofa:waiting"])
            gate = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]

            result, events, progress_lines, stages = self.launch_with(store, root, created["id"])

            self.assertEqual(result["pid"], 4242)
            self.assertEqual(store.issue(gate)["status"], "open")
            after = store.issue(created["id"])
            self.assertEqual(after["metadata"]["sofa"]["decision"]["state"], "waiting")
            self.assertIn("sofa:waiting", after["labels"])
            self.assertFalse(any(e["event"] == "decision.reconciled" for e in events), events)
            self.assertFalse(any("Reconciled" in line for line in progress_lines), progress_lines)
            self.assertIn(("diagnostics", "waiting"), stages)
            self.assertIn(("dispatch", "waiting"), stages)


if __name__ == "__main__":
    unittest.main()
