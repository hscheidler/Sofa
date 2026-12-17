"""The local classifier (qwen/strata) is single-slot: a controller must not run two classification steps at once,
or they contend and each runs to its deadline instead of finishing. The classifier has its own worker slot, so a
classification turn does not consume a delivery slot."""

import tempfile
import unittest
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
                  mock.patch("sofa.project_planner.health", return_value=("strata", None, [], None)),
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


if __name__ == "__main__":
    unittest.main()
