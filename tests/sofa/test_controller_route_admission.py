"""Regression guards for the alias-saturated admission gate in Controller.advance.

A delivery step carries its own pinned model route. When that route already runs at
its catalogue cap, the controller must leave the next item unclaimed: no claim, no
step log, no worker, no deadline. A gated step that still started would sit on a
deadline it cannot meet and fail as a TimeoutError after TimeoutError (the
validate-and-merge.adversarial-review outage that produced this gate).

The gate itself is introduced by the admission task; the saturated-route case is
red before that change exists (today every eligible step is claimed) and is the
executable proxy for the live reproduction that cannot run inside this checkout.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import controller


ALIAS = "z-ai/glm-5.3-flash"
VERIFIER = "deepseek/deepseek-chat"


class RouteAdmissionTests(unittest.TestCase):
    """C1/C2/C5 of the alias-admission task, as executable guards."""

    def saturated(self, steps, max_workers, caps=None):
        """One advance over `steps` with the catalogue caps pinned; returns the controller and what it did.

        `rows` is read inside the temporary directory, before it is removed, so a caller can assert what the
        store still shows for a step that was never admitted.
        """
        caps = {ALIAS: 8} if caps is None else caps
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            for name, spec in steps.items():
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
            with (mock.patch("sofa.controller.new_step_log",
                             return_value=root / "planner.jsonl") as new_step_log,
                  mock.patch("sofa.controller.activity") as activity,
                  mock.patch("sofa.controller.subprocess.Popen",
                             return_value=mock.MagicMock()) as popen,
                  mock.patch("sofa.controller.route_caps",
                             return_value=caps, create=True)):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": str(max_workers),
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
                calls = list(activity.call_args_list)
                rows = {row["id"]: row for row in store.list()}
            return c, popen, calls, rows, new_step_log

    def test_a_saturated_route_admits_only_its_cap(self):
        """Cap 8 on z-ai/glm-5.3-flash: nine bound steps admit eight; the ninth is never claimed, never
        logged, never started, so no worker exists for it and no deadline can expire (C1, C2, C9 proxy)."""
        steps = {f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                   delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)}
        c, popen, calls, rows, logs = self.saturated(steps, max_workers=12)
        admitted = {worker.info["issue"] for worker in c.workers.values()}
        self.assertEqual(8, len(admitted))
        gated = {f"item-step-{n}" for n in range(9)} - admitted
        self.assertEqual(1, len(gated))
        self.assertEqual(8, popen.call_count)
        self.assertEqual(8, logs.call_count)
        launched = [call for call in calls if call.args and call.args[0] in ("step.started", "issue.claimed")]
        self.assertEqual(8, len([call for call in launched if call.args[0] == "step.started"]))
        for item in gated:
            self.assertNotIn(item, c.workers)
            self.assertEqual("open", rows[item]["status"])
            self.assertIsNone(rows[item].get("assignee"))
            self.assertEqual([], [call for call in launched if call.kwargs.get("issue") == item])

    def test_model_less_steps_and_an_under_cap_route_stay_claimable(self):
        """Compute steps (no model) are never gated, and each model route with an idle slot still admits:
        with catalogue cap 1 per alias and nothing running, one step per alias is claimable, the cap is per
        alias rather than per provider, and SOFA_MAX_WORKERS is not repurposed as a per-alias cap (C5)."""
        steps = {
            "merge": dict(type="task", queue="q-merge", cursor="merge", delivery=True,
                          timeout_seconds=60),
            "implement": dict(type="task", queue="q-implement", cursor="implement", delivery=True,
                              timeout_seconds=60, model=ALIAS),
            "verify": dict(type="task", queue="q-verify", cursor="verify", delivery=True,
                           timeout_seconds=60, model=VERIFIER),
        }
        c, popen, _calls, _rows, _logs = self.saturated(steps, max_workers=4,
                                                       caps={ALIAS: 1, VERIFIER: 1})
        self.assertEqual(3, len(c.workers))
        self.assertEqual({"item-merge", "item-implement", "item-verify"}, set(c.workers))
        self.assertEqual(3, popen.call_count)
        self.assertEqual([], [worker for worker in c.workers.values() if worker.info.get("model") is None
                              and worker.info["issue"] != "item-merge"])

    def test_a_gated_step_is_never_started_or_logged(self):
        """C2: the step the saturated gate leaves unclaimed has no claim, no step log, no Popen and no
        Worker, so no deadline exists for it to miss (the TimeoutError loop in the reporter's step log)."""
        steps = {f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                   delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)}
        c, popen, calls, rows, logs = self.saturated(steps, max_workers=12)
        admitted = {worker.info["issue"] for worker in c.workers.values()}
        gated = [f"item-step-{n}" for n in range(9) if f"item-step-{n}" not in admitted]
        self.assertEqual(1, len(gated))
        item = gated[0]
        self.assertEqual(8, popen.call_count)
        self.assertEqual(8, logs.call_count)
        self.assertNotIn(item, c.workers)
        self.assertEqual("open", rows[item]["status"])
        self.assertIsNone(rows[item].get("assignee"))
        self.assertEqual([], [call for call in calls if call.args and call.args[0] == "step.started"
                              and call.kwargs.get("issue") == item])

    def test_a_saturated_route_pauses_only_itself(self):
        """C9 proxy, continue mirror: a saturated route skips only its own step this poll, so a later step on
        another route is still admitted while the saturated route's next item waits open in the queue."""
        steps = {**{f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                      delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)},
                 "verify": dict(type="task", queue="q-verify", cursor="verify", delivery=True,
                                timeout_seconds=60, model=VERIFIER)}
        c, _popen, _calls, rows, _logs = self.saturated(steps, max_workers=12)
        self.assertEqual({"item-verify"} | {f"item-step-{n}" for n in range(8)},
                         {worker.info["issue"] for worker in c.workers.values()})
        self.assertEqual("open", rows["item-step-8"]["status"])


if __name__ == "__main__":
    unittest.main()
