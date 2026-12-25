"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing. The classifier has its own worker slot, so a
classification turn does not consume a delivery slot. The module also covers the caps that profile resolution
sizes (the declared profile drives them, with no silent default) and the child env a started step receives
beside SOFA_CONFIG_PIN: its declared and its resolved profile."""

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from sofa import controller


class ClassifierSlotTests(unittest.TestCase):
    def controller_with(self, *running):
        c = controller.Controller.__new__(controller.Controller)
        c.steps = {"p.classify": {"cursor": "classify"}, "p.classify-indirect": {"cursor": "classify-indirect"},
                   "p.design": {"cursor": "design"}, "p.implement": {"cursor": "implement"}}
        c.workers = {step: controller.Worker({"step": step, "issue": step}, 0, []) for step in running}
        c.classifier_max = 1
        return c

    def test_no_classification_running_means_none_in_flight(self):
        self.assertEqual(self.controller_with("p.design", "p.implement").classifiers_running(), 0)

    def test_a_running_classification_is_counted(self):
        for step in ("p.classify", "p.classify-indirect"):
            with self.subTest(step=step):
                self.assertEqual(self.controller_with(step).classifiers_running(), 1)

    def test_delivery_steps_do_not_count_against_the_classifier(self):
        self.assertEqual(self.controller_with("p.design", "p.implement").classifiers_running(), 0)


class SingleScanDispatchTests(unittest.TestCase):
    """One store snapshot per advance, one claim per eligible step, and a drain stops further claims.

    Scanning the whole Store for every step probe and again for every claim made one advance take minutes on
    a 1,600-item store. Dispatch now reads `records()` once and filters/claims from that snapshot.
    """

    def test_one_scan_per_advance_and_one_claim_per_eligible_step(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            store.create(id="item-first", title="first", issue_type="task",
                         labels=["sofa:q-first", "sofa:next-first"])
            store.create(id="item-second", title="second", issue_type="task",
                         labels=["sofa:q-second", "sofa:next-second"])
            steps = {"first": dict(type="task", queue="first", cursor="first", timeout_seconds=60),
                     "second": dict(type="task", queue="second", cursor="second", timeout_seconds=60)}
            scans = []
            original = store.__class__.records
            def counting(self):
                scans.append(1)
                return original(self)
            with (mock.patch.object(store.__class__, "records", counting),
                  mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
            self.assertEqual(len(scans), 1)
            self.assertEqual({issue: worker.info["step"] for issue, worker in c.workers.items()},
                             {"item-first": "first", "item-second": "second"})
            claimed = {r["id"]: r["status"] for r in store.list()}
            self.assertEqual(claimed, {"item-first": "in_progress", "item-second": "in_progress"})

    def test_total_and_delivery_budgets_are_not_double_counted(self):
        # SOFA_MAX_WORKERS is the total in-flight limit (delivery + classifier). Delivery gets the rest of that
        # budget, not the whole thing plus the classifier budget again.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            steps = {}
            for name, queue, cursor in (
                    ("delivery.one", "q-d1", "d1"), ("delivery.two", "q-d2", "d2"),
                    ("delivery.three", "q-d3", "d3"), ("class.one", "q-c1", "classify"),
                    ("class.two", "q-c2", "classify-indirect")):
                steps[name] = dict(type="task", queue=queue, cursor=cursor, timeout_seconds=60)
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=["sofa:q-" + queue, "sofa:next-" + cursor])
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("deepseek/deepseek-v4.1-flash-1214", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "4",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.classifier_max = 2
                c.decisions_at = c.cursor_at = float("inf")
                c.advance()
            self.assertEqual(len(c.workers), 4)
            self.assertEqual(c.classifiers_running(), 2)
            self.assertEqual(len(c.workers) - c.classifiers_running(), 2)
            # Which delivery item stays open depends on the configured step order; exactly one must remain.
            unclaimed = [i for i in ("item-delivery.one", "item-delivery.two", "item-delivery.three")
                         if store.issue(i)["status"] == "open" and store.issue(i)["assignee"] is None]
            self.assertEqual(len(unclaimed), 1)

    def test_a_shutdown_during_advance_stops_claiming_more_steps(self):
        # A force shutdown or graceful drain can arrive while advance() is between claims. It must stop
        # dispatching instead of claiming every remaining eligible step first.
        for flag in ("draining", "force"):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                root = Path(tmp).resolve()
                store = controller._store(root)
                store.create(id="item-first", title="first", issue_type="task",
                             labels=["sofa:q-first", "sofa:next-first"])
                store.create(id="item-second", title="second", issue_type="task",
                             labels=["sofa:q-second", "sofa:next-second"])
                steps = {"first": dict(type="task", queue="first", cursor="first", timeout_seconds=60),
                         "second": dict(type="task", queue="second", cursor="second", timeout_seconds=60)}
                holder = {}
                def popen(*args, **kwargs):
                    setattr(holder["c"], flag, True)
                    return mock.MagicMock()
                with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                      mock.patch("sofa.controller.activity"),
                      mock.patch("sofa.project_planner.health", return_value=("local", None, [], None)),
                      mock.patch("sofa.controller.subprocess.Popen", side_effect=popen)):
                    c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                     "SOFA_STEP_LOG_DIR": str(root)}, steps)
                    holder["c"] = c
                    c.decisions_at = c.cursor_at = float("inf")
                    c.advance()
                self.assertEqual(len(c.workers), 1)
                rows = {r["id"]: r for r in store.list()}
                self.assertEqual(sum(1 for r in rows.values() if r["status"] == "in_progress"), 1)
                self.assertEqual(sum(1 for r in rows.values() if r["status"] == "open" and not r["assignee"]), 1)


class WipPriorityDispatchTests(unittest.TestCase):
    """Open pull requests are current work: finish them before starting new tasks."""

    def test_starts_new_work_names_only_planning_producers_and_worktree(self):
        self.assertTrue(controller.starts_new_work(
            "internal-intake.separate-defects",
            dict(process="internal-intake", cursor="separate-defects", queue="internal-issues")))
        self.assertTrue(controller.starts_new_work(
            "implement.worktree",
            dict(process="implement", cursor="worktree", delivery=True)))
        self.assertTrue(controller.starts_new_work(
            "self-improvement.scan-retrospectives",
            dict(process="self-improvement")))
        for name, spec in (
            ("validate-and-merge.adversarial-review",
             dict(process="validate-and-merge", cursor="adversarial-review", delivery=True)),
            ("validate-and-merge.merge",
             dict(process="validate-and-merge", cursor="merge", delivery=True)),
            ("implement.protect-tests",
             dict(process="implement", cursor="protect-tests", delivery=True)),
            ("implement.implement",
             dict(process="implement", cursor="implement", delivery=True)),
        ):
            self.assertFalse(controller.starts_new_work(name, spec), name)

    def test_pull_request_backlog_counts_actionable_pr_work_only(self):
        records = [
            {"id": "queued", "status": "open", "labels": ["sofa:q-pull-request"]},
            {"id": "active", "status": "in_progress", "labels": ["sofa:q-pull-request"]},
            {"id": "waiting", "status": "open", "labels": ["sofa:q-pull-request", "sofa:waiting"]},
            {"id": "held", "status": "open", "labels": ["sofa:q-pull-request", controller.HOLD]},
            {"id": "done", "status": "closed", "labels": ["sofa:q-pull-request"]},
        ]
        self.assertEqual(controller.pull_request_backlog(records), 2)

    def test_open_pull_requests_block_new_work_but_keep_reviews_and_started_tasks_moving(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            store = controller._store(root)
            store.create(id="item-pr", title="review me", issue_type="task",
                         labels=["sofa:q-pull-request", "sofa:next-adversarial-review"])
            store.create(id="item-protect", title="finish started task", issue_type="task",
                         labels=["sofa:q-ready", "sofa:next-protect-tests"])
            store.create(id="item-worktree", title="start new task", issue_type="task",
                         labels=["sofa:q-ready", "sofa:next-worktree"])
            store.create(id="item-plan", title="plan more work", issue_type="chore",
                         labels=["sofa:q-internal-issues", "sofa:next-separate-defects"])
            steps = {
                "internal-intake.separate-defects": dict(
                    type="chore", queue="internal-issues", cursor="separate-defects",
                    process="internal-intake", timeout_seconds=60, model="deepseek/deepseek-v4.1-flash-1214"),
                "implement.worktree": dict(
                    type="task", queue="ready", cursor="worktree", process="implement",
                    delivery=True, timeout_seconds=60),
                "implement.protect-tests": dict(
                    type="task", queue="ready", cursor="protect-tests", process="implement",
                    delivery=True, timeout_seconds=60, model="deepseek/deepseek-v4.1-flash-1214"),
                "validate-and-merge.adversarial-review": dict(
                    type="task", queue="pull-request", cursor="adversarial-review",
                    process="validate-and-merge", delivery=True, timeout_seconds=60,
                    model="deepseek/deepseek-v4.1-flash-1214"),
            }
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("deepseek/deepseek-v4.1-flash-1214", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "8",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.cursor_at = c.reviews_at = float("inf")
                c.advance()
            # Reviews and started implementation work continue; new tasks and planning wait.
            self.assertIn("item-pr", c.workers)
            self.assertIn("item-protect", c.workers)
            self.assertNotIn("item-worktree", c.workers)
            self.assertNotIn("item-plan", c.workers)
            self.assertEqual(store.issue("item-worktree")["status"], "open")
            self.assertEqual(store.issue("item-plan")["status"], "open")

            # Once the actionable PR backlog is gone, new work is claimable again.
            store.close("item-pr", "merged")
            with (mock.patch("sofa.controller.new_step_log", return_value=root / "planner.jsonl"),
                  mock.patch("sofa.controller.activity"),
                  mock.patch("sofa.project_planner.health", return_value=("deepseek/deepseek-v4.1-flash-1214", None, [], None)),
                  mock.patch("sofa.controller.subprocess.Popen")):
                c2 = controller.Controller(root, {"SOFA_MAX_WORKERS": "8",
                                                  "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c2.decisions_at = c2.cursor_at = c2.reviews_at = float("inf")
                c2.advance()
            self.assertIn("item-worktree", c2.workers)
            self.assertIn("item-plan", c2.workers)


class ProfileResolutionTests(unittest.TestCase):
    """dc-10 sensors for concurrency_limits' profile resolution.

    Guards the profile_name swap at the concurrency_limits call site
    (src/sofa/controller.py): the declared profile keeps driving the worker
    caps (chufu's "mvp", sofa-native's "sofa"), the planner fallback still
    resolves when no profile is declared, an explicit profile outranks the
    planner, and a template declaring neither falls through the try/except
    to (1, 1) without resolving any profile.
    """

    def test_concurrency_limits_resolves_the_declared_profile(self):
        seen = []

        def load_profile(name=None):
            seen.append(name)
            return {"scheduling": {"concurrency": {"per_project": 4, "classifier": 2}}}, {}

        def limits(template):
            with (mock.patch("sofa.project_config.load_workflow",
                             return_value=({}, template, {})),
                  mock.patch("sofa.profile.load_profile", side_effect=load_profile)):
                return controller.concurrency_limits(Path("/project"))

        self.assertEqual(limits({"profile": "mvp"}), (4, 2))
        self.assertEqual(limits({"planner": "chufu-planner"}), (4, 2))
        self.assertEqual(limits({"profile": "mvp", "planner": "chufu-planner"}), (4, 2))
        self.assertEqual(seen, ["mvp", "chufu-planner", "mvp"])
        seen.clear()
        self.assertEqual(limits({}), (1, 1))   # a bare template is refused, not defaulted
        self.assertEqual(seen, [])


class WorkerEnvProfileTests(unittest.TestCase):
    """dc-10 sensors for the advance() worker env (src/sofa/controller.py:748-755).

    The child env must carry the spec's declared/resolved profile beside
    SOFA_CONFIG_PIN, sourced from the spec, with empty-string defaults when
    the spec omits them. No pre-existing case inspects Popen's env, so any
    edit on those lines used to ship silently.
    """

    def test_the_worker_env_carries_declared_and_resolved_profiles_from_the_spec(self):
        # A step spec carries the workflow's `type`/`next` fields too: step_selector and the
        # workflow validator read them, and a spec missing one turns this env assertion into
        # a KeyError from unrelated code instead of a result about the env.
        steps = {"p.implement": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                     stamp="pin-123", declared_profile="mvp", resolved_profile="sofa"),
                 "p.verify": dict(type="task", command=["/usr/bin/true"], timeout_seconds=60, next=None,
                                  stamp="pin-456")}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            # advance() claims from the Store snapshot it reads (store.ready_from), never from the
            # module-level ready() probe: a patched probe claims nothing, Popen is never called, and
            # the env unpack below fails on an empty result instead of asserting about the env. One
            # real open item per step, labelled with that step, is what starts both workers here.
            store = controller._store(root)
            for name in steps:
                store.create(id="item-" + name, title=name, issue_type="task",
                             labels=[controller.PREFIX + name])
            with ExitStack() as stack:
                stack.enter_context(mock.patch("sofa.controller.new_step_log",
                                               return_value=root / "planner.jsonl"))
                stack.enter_context(mock.patch("sofa.controller.activity"))
                # Neither the ledger nor the provider budget is this case's subject: a real one
                # reads project state this fixture does not have, and a fault there would mask
                # the env dict this case exists to pin.
                ledger = stack.enter_context(mock.patch("sofa.controller.Ledger"))
                ledger.return_value.paused_reason.return_value = None
                ledger.return_value.clear_reconciled_pause.return_value = False
                stack.enter_context(mock.patch("sofa.provider_budget.from_gateway",
                                               side_effect=OSError("no gateway in this fixture")))
                popen = stack.enter_context(mock.patch("sofa.controller.subprocess.Popen"))
                c = controller.Controller(root, {"SOFA_MAX_WORKERS": "3",
                                                 "SOFA_STEP_LOG_DIR": str(root)}, steps)
                c.decisions_at = c.reviews_at = c.cursor_at = float("inf")
                c.advance()
        first, second = (call.kwargs["env"] for call in popen.call_args_list)
        self.assertEqual(first["SOFA_CONFIG_PIN"], "pin-123")
        self.assertEqual(first["SOFA_DECLARED_PROFILE"], "mvp")
        self.assertEqual(first["SOFA_RESOLVED_PROFILE"], "sofa")
        self.assertEqual(second["SOFA_DECLARED_PROFILE"], "")
        self.assertEqual(second["SOFA_RESOLVED_PROFILE"], "")
        self.assertEqual(second["SOFA_CONFIG_PIN"], "pin-456")


if __name__ == "__main__":
    unittest.main()
