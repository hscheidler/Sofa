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
import threading
import unittest
from pathlib import Path
from unittest import mock

from sofa import controller


ALIAS = "z-ai/glm-5.3-flash"
VERIFIER = "deepseek/deepseek-chat"


class RouteAdmissionTests(unittest.TestCase):
    """C1/C2/C5 of the alias-admission task, as executable guards."""

    def test_route_running_and_cap_count_workers_per_alias(self):
        """C1/C5: the gate counts in-flight workers by their pinned alias, not by provider or by
        SOFA_MAX_WORKERS, and an alias the catalogue does not list falls back to the gateway's serial cap of
        one instead of blocking forever (nor never blocking)."""
        c = controller.Controller.__new__(controller.Controller)
        c.lock = threading.Lock()
        c.route_caps = {ALIAS: 3}
        c.workers = {"item-a": controller.Worker({"step": "s", "issue": "item-a", "model": ALIAS}, 0, []),
                     "item-b": controller.Worker({"step": "s", "issue": "item-b"}, 0, [])}
        self.assertEqual(1, c.route_running(ALIAS))
        self.assertEqual(0, c.route_running(VERIFIER))
        self.assertEqual(3, c.route_cap(ALIAS))
        self.assertEqual(1, c.route_cap(VERIFIER))
        for caps in (None, {}, {"nonsense/alias": "not-a-number"}):
            c.route_caps = caps
            self.assertEqual(1, c.route_cap("nonsense/alias"))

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

    def test_route_caps_reaches_project_config_catalogue_caps(self):
        """The admission gate must read the real project_config cap seam, not a missing symbol that
        degrades every alias to the serial cap 1 (route.cap_unavailable would otherwise hide it)."""
        c = controller.Controller.__new__(controller.Controller)
        c.repo = "/repo"
        c.route_caps = {}
        c.route_caps_loaded = False
        c.route_caps_error = None
        with mock.patch("sofa.project_config.route_parallel_caps", return_value={ALIAS: 8}) as caps:
            c.load_route_caps()
        caps.assert_called_once_with()
        self.assertIsNone(c.route_caps_error)
        self.assertEqual(c.route_caps, {ALIAS: 8})
        self.assertEqual(c.route_cap(ALIAS), 8)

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
        self.assertIsNone(c.workers["item-merge"].info.get("model"))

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
        self.assertEqual([], [worker for worker in c.workers.values() if worker.info["issue"] == item])
        self.assertEqual("open", rows[item]["status"])
        self.assertIsNone(rows[item].get("assignee"))
        self.assertEqual([], [call for call in calls if call.args and call.args[0] == "step.started"
                              and call.kwargs.get("issue") == item])
        # The gate, not an unrelated skip, left the item unclaimed: exactly one saturated-route event names
        # its step, its alias and the catalogue cap, and neither a claim nor a start was recorded for it.
        saturated = [call for call in calls if call.args and call.args[0] == "route.saturated"]
        self.assertEqual(1, len(saturated))
        self.assertEqual(item.removeprefix("item-"), saturated[0].kwargs.get("step"))
        self.assertEqual(ALIAS, saturated[0].kwargs.get("model"))
        self.assertEqual(8, saturated[0].kwargs.get("cap"))
        started = [call.kwargs.get("step") for call in calls
                   if call.args and call.args[0] == "step.started"]
        self.assertEqual(8, len(started))
        self.assertNotIn(item.removeprefix("item-"), started)

    def test_a_saturated_route_pauses_only_itself(self):
        """C9 proxy, continue mirror: a saturated route skips only its own step this poll, so a later step on
        another route is still admitted while the saturated route's next item waits open in the queue."""
        steps = {**{f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                      delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)},
                 "verify": dict(type="task", queue="q-verify", cursor="verify", delivery=True,
                                timeout_seconds=60, model=VERIFIER)}
        c, _popen, calls, rows, _logs = self.saturated(steps, max_workers=12)
        self.assertEqual({"item-verify"} | {f"item-step-{n}" for n in range(8)},
                         {worker.info["issue"] for worker in c.workers.values()})
        self.assertEqual("open", rows["item-step-8"]["status"])
        # C9 proxy: the deferral is one saturated-route event on the glm alias, not a failure, a hold or a
        # timeout, and it does not stop the deepseek verifier step from being admitted in the same poll.
        saturated = [call for call in calls if call.args and call.args[0] == "route.saturated"]
        self.assertEqual(1, len(saturated))
        self.assertEqual("step-8", saturated[0].kwargs.get("step"))
        self.assertEqual(ALIAS, saturated[0].kwargs.get("model"))
        others = {call.args[0] for call in calls if call.args}
        self.assertFalse(others & {"model.deferred", "step.failed", "issue.disposition"})
        self.assertEqual([VERIFIER], [worker.info["model"] for worker in c.workers.values()
                                      if worker.info["issue"] == "item-verify"])

    def test_an_unreadable_catalogue_degrades_to_the_serial_cap(self):
        """Findings e050fbe5/64da9009/7e631965/9bdf15b0: the outage arms no other case reaches. A raising
        catalogue and a non-mapping one both leave construction working, report exactly once, and gate a pinned
        alias at the serial cap of 1 while a model-less step is still admitted."""
        for broken in (OSError("catalogue unreadable"), ["not", "a", "map"]):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                root = Path(tmp).resolve()
                store = controller._store(root)
                steps = {"merge": dict(type="task", queue="q-merge", cursor="merge", delivery=True,
                                       timeout_seconds=60),
                         "implement-0": dict(type="task", queue="q-implement-0", cursor="implement",
                                             delivery=True, timeout_seconds=60, model=ALIAS),
                         "implement-1": dict(type="task", queue="q-implement-1", cursor="implement",
                                             delivery=True, timeout_seconds=60, model=ALIAS)}
                for name, spec in steps.items():
                    store.create(id="item-" + name, title=name, issue_type="task",
                                 labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
                catalogue = (mock.Mock(side_effect=broken) if isinstance(broken, Exception)
                             else mock.Mock(return_value=broken))
                with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                      mock.patch("sofa.controller.activity") as activity,
                      mock.patch("sofa.controller.subprocess.Popen", return_value=mock.MagicMock()),
                      mock.patch("sofa.controller.route_caps", catalogue, create=True)):
                    c = controller.Controller(root, {"SOFA_MAX_WORKERS": "4",
                                                     "SOFA_STEP_LOG_DIR": str(root)}, steps)
                    self.assertEqual({}, c.route_caps)
                    self.assertEqual(1, c.route_cap(ALIAS))
                    c.decisions_at = c.cursor_at = float("inf")
                    c.advance()
                    reported = [call for call in activity.call_args_list
                                if call.args and call.args[0] == "route.cap_unavailable"]
                self.assertEqual(1, len(reported))
                admitted = {worker.info["issue"] for worker in c.workers.values()}
                self.assertIn("item-merge", admitted)
                gated = admitted & {"item-implement-0", "item-implement-1"}
                self.assertEqual(1, len(gated))

    def test_classification_keeps_its_own_slots_under_a_gateway_cap(self):
        """Finding f1c6bb95: classification is the local zero-cost route with its own profile slots, so a
        catalogue cap of 1 must not serialise it — the gate composes with classifier_max, not instead of it."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            steps = {f"classify-{n}": dict(type="task", queue=f"q-classify-{n}", cursor="classify",
                                           delivery=True, timeout_seconds=60, model="qwen/strata")
                     for n in range(3)}
            for name, spec in steps.items():
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity") as activity,
                  mock.patch("sofa.controller.subprocess.Popen", return_value=mock.MagicMock()) as popen,
                  mock.patch("sofa.controller.route_caps", return_value={"qwen/strata": 1}, create=True)):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "4",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.classifier_max = 3
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
                calls = list(activity.call_args_list)
            self.assertEqual(3, len(c.workers))
            self.assertEqual(3, popen.call_count)
            self.assertEqual([], [call for call in calls
                                  if call.args and call.args[0] == "route.saturated"])

    def test_a_still_saturated_route_is_not_relogged_every_poll(self):
        """Finding ec9fd947: a saturated route gates its item on every poll, so the event is bounded to one per
        route per window instead of one per poll, and the held item stays open."""
        steps = {f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                   delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            for name, spec in steps.items():
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity") as activity,
                  mock.patch("sofa.controller.subprocess.Popen", return_value=mock.MagicMock()),
                  mock.patch("sofa.controller.route_caps", return_value={ALIAS: 8}, create=True)):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "12",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
                for worker in c.workers.values():
                    worker.process = None  # nothing exited: the eight workers stay supervised
                c.poll_at = 0
                c.advance()
                saturated = [call for call in activity.call_args_list
                             if call.args and call.args[0] == "route.saturated"]
                self.assertEqual(1, len(saturated))
                self.assertEqual(8, len(c.workers))


    def test_status_names_the_saturated_route_only_while_a_step_is_gated(self):
        """C4: status() reports route_saturated as {alias: in_flight} exactly when this poll gated a
        step; without a gate the key is absent, and the report gains it additively, so no key the
        report carried before the change is dropped."""
        steps = {f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                   delivery=True, timeout_seconds=60, model=ALIAS) for n in range(9)}
        for cap, gated in ((8, True), (9, False)):
            with self.subTest(cap=cap), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                root = Path(tmp).resolve()
                store = controller._store(root)
                for name, spec in steps.items():
                    store.create(id="item-" + name, title=name, issue_type="task",
                                 labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
                with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                      mock.patch("sofa.controller.activity"),
                      mock.patch("sofa.controller.subprocess.Popen", return_value=mock.MagicMock()),
                      mock.patch("sofa.controller.route_caps", return_value={ALIAS: cap}, create=True)):
                    c = controller.Controller(root, {"SOFA_MAX_WORKERS": "12",
                                                     "SOFA_STEP_LOG_DIR": str(root)}, steps)
                    c.decisions_at = c.cursor_at = float("inf")
                    c.advance()
                    report = c.status()
                if gated:
                    self.assertEqual({ALIAS: 8}, report["route_saturated"])
                    for key in ("pid", "state", "log", "step_logs", "active_steps", "uptime_seconds",
                                "workflow_version", "error", "self_deploy"):
                        self.assertIn(key, report)
                    self.assertEqual("running", report["state"])
                    self.assertEqual(8, len(report["active_steps"]))
                    # Value-level pins, not presence only: step_logs is the env value this test set, and this
                    # controller was built outside launch, so log reads None instead of raising KeyError.
                    self.assertEqual(str(root), report["step_logs"])
                    self.assertIsNone(report["log"])
                else:
                    self.assertNotIn("route_saturated", report)

    def test_releasing_a_saturated_route_emits_free_and_admits_the_gated_item(self):
        """C4: the saturated route also says when it frees. Finishing the pinned workers emits
        route.free naming the alias, the gated item is admitted on the freed slot, and the status
        key is gone once no step was gated this poll."""
        steps = {f"step-{n}": dict(type="task", queue=f"implement-{n}", cursor="implement",
                                   delivery=True, timeout_seconds=60, next=None, model=ALIAS)
                 for n in range(9)}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            for name, spec in steps.items():
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=["sofa:q-" + spec["queue"], "sofa:next-" + spec["cursor"]])
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity") as activity,
                  mock.patch("sofa.controller.subprocess.Popen", return_value=mock.MagicMock()),
                  mock.patch("sofa.controller.route_caps", return_value={ALIAS: 8}, create=True)):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "12",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
                self.assertEqual(8, len(c.workers))
                for worker in c.workers.values():
                    worker.process = mock.MagicMock()
                    worker.process.poll.return_value = 0
                c.poll_at = 0
                c.advance()
                frees = [call for call in activity.call_args_list
                         if call.args and call.args[0] == "route.free"]
                # Exactly one: all eight completions share one alias, so the first release emits route.free and
                # the pop-once guard in route_freed silences the other seven (one activity per transition).
                self.assertEqual(1, len(frees))
                self.assertEqual(ALIAS, frees[0].kwargs.get("model"))
                self.assertEqual(1, len(c.workers))
                self.assertEqual("step-8", next(iter(c.workers.values())).info["step"])
                self.assertNotIn("route_saturated", c.status())

    def test_status_reports_none_for_unset_log_env_keys(self):
        """Finding 1c2c7f36: a controller built outside launch, with neither SOFA_CONTROLLER_LOG nor
        SOFA_STEP_LOG_DIR in its env, reports None for both keys instead of raising KeyError, so the
        report shape the rider documents is the one a probe actually gets."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            with mock.patch("sofa.controller.activity"):
                c = controller.Controller.__new__(controller.Controller)
                c.lock = threading.Lock()
                c.workers = {}
                c.unavailable = {}
                c.route_saturated = {}
                c.env = {}
                c.repo = root
                c.steps = {}
                c.started = 0
                c.draining = False
                c.error = None
                report = c.status()
        self.assertIn("log", report)
        self.assertIn("step_logs", report)
        self.assertIsNone(report["log"])
        self.assertIsNone(report["step_logs"])


if __name__ == "__main__":
    unittest.main()
