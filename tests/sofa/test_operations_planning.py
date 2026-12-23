"""Operations planning: dedupe, group, classify and define-done before implementation."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa import operations, planning
from sofa.profile import load_profile
from sofa.runner import answer_schema
from sofa.storage import Store

REVISION = "a" * 40
OWNER = "operator"


def _assessment(*, priority="normal", change_risk="low", severity="minor", disposition="assessed"):
    return {
        "impact": "indirect", "likelihood": "rare", "severity": severity,
        "change_risk": change_risk, "reversibility": "readily-reversible", "cost_band": "s",
        "priority": priority, "source_trust": "confirmed-in-code",
        "evidence_strength": "static-reasoning", "disposition": disposition,
        "value": "diagnostic coverage", "basis": "code and criteria", "rollback": "revert commit",
        "performance_only": False, "measurement": None, "scope_changes_cost": False, "question": "",
    }


def _policy(**extra):
    return {
        "ranks": {"priority": {"urgent": 0, "high": 1, "normal": 2, "low": 3, "backlog": 4, "unknown": 8}},
        "risk": {"low": {"human_gate": "none"}, "medium": {"human_gate": "none"},
                 "high": {"human_gate": "required"}, "extreme": {"human_gate": "required"}},
        "severity": {"minor": {"human_gate": "none"}, "major": {"human_gate": "none"},
                     "critical": {"human_gate": "required"}},
        "owner": OWNER, "gate_seconds": 3600, "class_queues": {}, "entry_steps": {},
        "diagnostic_limit": 3, **extra,
    }


def _criterion(identifier="c1", artifact="tests/sofa/test_x.py", expected="diagnostic fires"):
    return {"id": identifier, "kind": "executable", "check": "run the diagnostic test",
            "expected": expected, "artifact": artifact}


def _parent(store, identifier, *, work_class="defect"):
    metadata = {"sofa": {
        "schema_version": 1,
        "source": {"path": "internal", "revision": REVISION,
                   "entry_sha256": hashlib.sha256(identifier.encode()).hexdigest()},
        "work_class": work_class, "assessment": _assessment(), "diagnostics": [],
        "reproduction": {"diagnostic_gaps": ["missing diagnostic"], "reason": "not reproduced",
                         "status": "not-reproduced"},
    }}
    store.create(id=identifier, title="Defect " + identifier, description="Defect body " + identifier,
                 issue_type="chore", metadata=metadata, labels=["sofa:q-internal-defects"])
    return identifier


def _task(store, parent, key, *, title=None, description=None, touchpoints=("src/sofa/x.py",),
          next_step="dedupe", criterion=None, assessment=None, extra_meta=None):
    parent_item = store.issue(parent)
    parent_meta = parent_item["metadata"]["sofa"]
    tid = planning.derived(parent, "diagnostic", key)
    description = description or ("Add diagnostic for " + key)
    criterion = criterion or _criterion()
    meta = {
        "schema_version": 1, "origin_run": "parent-run", "parent": parent, "base": REVISION,
        "work_class": "operations", "assessment": assessment or _assessment(), "pool": "chufu",
        "process_version": "v0", "done_criteria": [criterion],
        "required_links": [[parent, "discovered-from"]], "touchpoints": list(touchpoints),
        "next_step": next_step, "source": operations.source_for_task(parent_meta, description),
    }
    if extra_meta:
        meta.update(extra_meta)
    labels = ["sofa:task-" + tid, "sofa:q-operations", "sofa:next-" + next_step]
    store.create(id=tid, title=title or ("Diagnostic " + key), description=description,
                 issue_type="task", labels=labels, metadata={"sofa": meta},
                 dependencies=[{"type": "discovered-from", "target_id": parent}])
    parent_meta["diagnostics"] = [*parent_meta.get("diagnostics", []), tid]
    store.update(parent, metadata={"sofa": {"diagnostics": parent_meta["diagnostics"]}})
    return store.issue(tid)


def _claim(store, iid, actor):
    store.update(iid, set={"status": "in_progress", "assignee": actor})
    return store.issue(iid)


def _project(store, iid, step, *, queue="operations", next_step, process="operations-planning",
             process_name=None, out, run="run-1", actor="sofa-run-1", trace=None, policy=None):
    item = _claim(store, iid, actor)
    pin = {"step": step, "queue": queue, "next": next_step,
           "process": process_name or process, "version": "v1",
           "policy": policy or _policy(), "base": REVISION}
    planning.project(store, item["id"], run, actor, trace or (step + "-trace"), pin, out)
    return store.issue(iid)


class OperationsPlanningProfileTests(unittest.TestCase):
    def test_profiles_route_operations_through_planning_not_direct_implement(self):
        for name in ("sofa", "mvp"):
            with self.subTest(name=name):
                profile, _ = load_profile(name=name)
                processes = {process["name"]: process for process in profile["processes"]}
                process = processes["operations-planning"]
                self.assertEqual(process["in"], "operations")
                self.assertEqual(process["graph"], "dedupe -> group-operations -> classify -> define-done")
                self.assertEqual(process["out"], "ready-for-implementation")
                self.assertNotIn("operations", processes["implement"]["in"])
                self.assertIn("operations-planning", planning.PLANNING_PROCESSES)

    def test_operations_classify_schema_fixes_impact_indirect(self):
        group_schema = answer_schema({"step": "group-operations", "policy": {}})["properties"]
        self.assertEqual({"members", "touchpoints", "evidence"} - set(group_schema), set())
        bundle = {"step": "classify", "process": "operations-planning", "policy": {"ranks": {}}}
        schema = answer_schema(bundle)
        impact = schema["properties"]["assessment"]["properties"]["impact"]
        self.assertEqual(impact["enum"], ["indirect"])
        ordinary = answer_schema({"step": "classify", "process": "internal-defect", "policy": {"ranks": {}}})
        self.assertNotEqual(
            ordinary["properties"]["assessment"]["properties"]["impact"].get("enum"), ["indirect"])


class OperationsQueueMigrationTests(unittest.TestCase):
    def test_migration_enqueues_legacy_task_once_and_leaves_closed_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent = _parent(store, "sofa-parent-1")
            legacy = _task(store, parent, "gap-1", next_step="worktree",
                           extra_meta={"released_by": "parent-run", "approval_required": False})
            legacy_meta = legacy["metadata"]["sofa"]
            legacy_meta.pop("source")
            legacy_meta["next_step"] = "worktree"
            store.update(legacy["id"], metadata={"sofa": legacy_meta},
                         remove=["sofa:next-dedupe"], add=["sofa:q-operations"])
            closed = _task(store, parent, "gap-closed", next_step="worktree")
            store.close(closed["id"], "done earlier")

            first = operations.migrate_operations_queue(store)
            self.assertEqual(first["migrated"], 1)
            self.assertEqual(first["ids"], [legacy["id"]])
            moved = store.issue(legacy["id"])
            meta = moved["metadata"]["sofa"]
            self.assertEqual(meta["next_step"], "dedupe")
            self.assertEqual(meta["source"]["path"], "internal")
            self.assertEqual(meta["source"]["revision"], REVISION)
            self.assertEqual(meta["source"]["entry_sha256"],
                             hashlib.sha256(moved["description"].encode()).hexdigest())
            self.assertIn("sofa:q-operations", moved["labels"])
            self.assertIn("sofa:next-dedupe", moved["labels"])
            self.assertNotIn("sofa:next-worktree", moved["labels"])
            self.assertEqual(store.issue(closed["id"])["status"], "closed")

            second = operations.migrate_operations_queue(store)
            self.assertEqual(second["migrated"], 0)
            self.assertEqual(store.issue(legacy["id"])["metadata"]["sofa"]["source"], meta["source"])

    def test_diagnostic_coverage_enqueues_task_and_operations_is_not_directly_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent = _parent(store, "sofa-parent-2")
            parent_item = store.issue(parent)
            plan_meta = parent_item["metadata"]["sofa"]
            plan_meta.update(next_step="diagnostic-coverage", diagnostics=[])
            store.update(parent, metadata={"sofa": plan_meta})
            _claim(store, parent, "sofa-run-1")
            pin = {"step": "diagnostic-coverage", "queue": "internal-defects", "next": "classify",
                   "process": "internal-defect", "version": "v1", "policy": _policy(), "base": REVISION}
            output = {"tasks": [{
                "title": "Record diagnostic field", "description": "Emit the field on refusal.",
                "gap": "missing diagnostic", "criteria": [_criterion()],
                "touchpoints": ["src/sofa/example.py"],
                "assessment": _assessment(),
            }]}
            planning.project(store, parent, "parent-run", "sofa-run-1", "trace-diag", pin, output)
            parent_meta = store.issue(parent)["metadata"]["sofa"]
            task_id, = parent_meta["diagnostics"]
            task = store.issue(task_id)
            self.assertEqual(task["metadata"]["sofa"]["next_step"], "dedupe")
            self.assertIn("sofa:q-operations", task["labels"])
            self.assertIn("sofa:next-dedupe", task["labels"])
            self.assertEqual(task["metadata"]["sofa"]["source"]["path"], "internal")
            from sofa.decisions import offers
            status = offers(store)
            self.assertNotIn(task_id, status.get("tasks", []))


class OperationsPlanningProjectionTests(unittest.TestCase):
    def test_dedupe_routes_unique_to_group_and_merges_duplicate_into_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent_a = _parent(store, "sofa-parent-a")
            parent_b = _parent(store, "sofa-parent-b")
            first = _task(store, parent_a, "gap-a", criterion=_criterion("c1"))
            duplicate = _task(store, parent_b, "gap-b", criterion=_criterion("c1", expected="duplicate fires"))

            routed = _project(store, first["id"], "dedupe", next_step="group-operations",
                              out={"decision": "unique", "evidence": "no matching open task",
                                   "compared": [duplicate["id"]]})
            self.assertEqual(routed["metadata"]["sofa"]["next_step"], "group-operations")
            self.assertIn("sofa:q-operations", routed["labels"])
            self.assertIn("sofa:next-group-operations", routed["labels"])

            closed = _project(store, duplicate["id"], "dedupe", next_step="group-operations",
                              actor="sofa-run-2", trace="dedupe-duplicate",
                              out={"decision": "duplicate", "original": first["id"],
                                   "evidence": "same diagnostic gap", "compared": [first["id"]]})
            self.assertEqual(closed["status"], "closed")
            self.assertIn(first["id"], closed["close_reason"])
            original = store.issue(first["id"])
            original_meta = original["metadata"]["sofa"]
            self.assertIn(duplicate["id"], original_meta["duplicate_sources"])
            identifiers = {c["id"] for c in original_meta["done_criteria"]}
            self.assertEqual(len(identifiers), 2)
            self.assertTrue(any(c["expected"] == "duplicate fires" for c in original_meta["done_criteria"]))
            self.assertIn((first["id"], "duplicates"),
                          {(edge["target"], edge["type"]) for edge in store.links(closed["id"])})
            self.assertIn((parent_b, "discovered-from"),
                          {(edge["target"], edge["type"]) for edge in store.links(first["id"])})

    def test_group_operations_folds_members_criteria_provenance_and_closes_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent_a = _parent(store, "sofa-parent-g1")
            parent_b = _parent(store, "sofa-parent-g2")
            holder = _task(store, parent_a, "gap-g1", touchpoints=["src/sofa/x.py"],
                           criterion=_criterion("c1", expected="holder diagnostic"), next_step="group-operations")
            member = _task(store, parent_b, "gap-g2", touchpoints=["src/sofa/x.py"],
                           criterion=_criterion("c1", expected="member diagnostic"), next_step="group-operations")

            checked = planning.checked_output(
                {"step": "group-operations", "policy": _policy()},
                {"metadata": {"sofa": holder["metadata"]["sofa"]}},
                {"members": [member["id"]], "touchpoints": ["src/sofa/x.py"], "evidence": "same diagnostic path"},
                {"operations_tasks": [{"id": member["id"]}]})
            self.assertEqual(checked["members"], [member["id"]])
            with self.assertRaisesRegex(Refused, "unknown operations task"):
                planning.checked_output(
                    {"step": "group-operations", "policy": _policy()},
                    {"metadata": {"sofa": holder["metadata"]["sofa"]}},
                    {"members": ["sofa-missing"], "touchpoints": [], "evidence": "x"},
                    {"operations_tasks": [{"id": member["id"]}]})

            grouped = _project(
                store, holder["id"], "group-operations", next_step="classify",
                out={"members": [member["id"]], "touchpoints": ["src/sofa/x.py", "tests/sofa/test_x.py"],
                     "evidence": "same diagnostic path"})
            meta = grouped["metadata"]["sofa"]
            self.assertEqual(meta["next_step"], "classify")
            self.assertEqual(meta["grouping"]["members"], [member["id"]])
            self.assertEqual([entry["id"] for entry in meta["grouped_tasks"]], [member["id"]])
            self.assertEqual(len({c["id"] for c in meta["done_criteria"]}), 2)
            self.assertTrue(any(c["expected"] == "member diagnostic" for c in meta["done_criteria"]))
            self.assertIn("tests/sofa/test_x.py", meta["touchpoints"])
            self.assertIn("sofa:next-classify", grouped["labels"])
            absorbed = store.issue(member["id"])
            self.assertEqual(absorbed["status"], "closed")
            self.assertIn(holder["id"], absorbed["close_reason"])
            self.assertEqual(absorbed["metadata"]["sofa"]["grouped_into"], holder["id"])
            self.assertIn((holder["id"], "grouped-into"),
                          {(edge["target"], edge["type"]) for edge in store.links(member["id"])})
            self.assertIn((parent_b, "discovered-from"),
                          {(edge["target"], edge["type"]) for edge in store.links(holder["id"])})

    def test_group_candidates_rank_shared_area_and_bound_the_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent = _parent(store, "sofa-parent-c")
            current = _task(store, parent, "current", touchpoints=["src/sofa/shared.py"])
            related = _task(store, parent, "related", touchpoints=["src/sofa/shared.py"])
            unrelated = _task(store, parent, "unrelated", touchpoints=["src/sofa/other.py"],
                              criterion=_criterion(artifact="tests/sofa/test_other.py"),
                              description="Different component zzz")
            candidates = operations.group_candidates(store, current)
            ids = [candidate["id"] for candidate in candidates]
            self.assertIn(related["id"], ids)
            self.assertLessEqual(len(ids), operations.GROUP_LIMIT)
            self.assertNotIn(current["id"], ids)
            self.assertTrue(any(candidate["id"] == related["id"]
                                and "src/sofa/shared.py" in candidate["shared_areas"] for candidate in candidates))
            self.assertNotIn(unrelated["id"], [c["id"] for c in candidates
                                               if c["shared_areas"]])

    def test_classify_and_define_done_release_to_ready_for_implementation(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent = _parent(store, "sofa-parent-r")
            task = _task(store, parent, "gap-r", next_step="classify")

            classified = _project(store, task["id"], "classify", next_step="define-done",
                                  out={"assessment": _assessment(priority="high")})
            self.assertEqual(classified["metadata"]["sofa"]["assessment"]["priority"], "high")
            self.assertEqual(classified["priority"], 1)
            self.assertEqual(classified["metadata"]["sofa"]["next_step"], "define-done")

            released = _project(
                store, task["id"], "define-done", next_step="ready-for-implementation",
                actor="sofa-run-2", trace="define-done-trace",
                out={"design": "Emit the missing diagnostic and guard it.",
                     "criteria": [_criterion("c1", expected="new diagnostic fires")]})
            meta = released["metadata"]["sofa"]
            self.assertEqual(released["status"], "open")
            self.assertEqual(meta["next_step"], "worktree")
            self.assertEqual(meta["released_by"], meta["origin_run"])
            self.assertFalse(meta["approval_required"])
            self.assertIn("sofa:q-ready-for-implementation", released["labels"])
            self.assertNotIn("sofa:q-operations", released["labels"])
            self.assertNotIn("sofa:step-pending", released["labels"])
            self.assertFalse([label for label in released["labels"] if label.startswith("sofa:next-")])
            from sofa.decisions import offers, validate_task
            validate_task(store, {**released, "issue_type": "task"})
            validate_task(store, released)
            self.assertIn(task["id"], offers(store)["tasks"])

    def test_high_risk_operations_task_routes_to_referee_risk_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            parent = _parent(store, "sofa-parent-h")
            task = _task(store, parent, "gap-h", next_step="define-done",
                         assessment=_assessment(change_risk="high"))
            released = _project(
                store, task["id"], "define-done", next_step="ready-for-implementation",
                out={"design": "Risky diagnostic change.",
                     "criteria": [_criterion("c1")]})
            meta = released["metadata"]["sofa"]
            self.assertTrue(meta["approval_required"])
            self.assertEqual(meta["next_step"], "referee")
            self.assertIn("sofa:q-ready-for-implementation", released["labels"])
            self.assertIn("sofa:next-referee", released["labels"])
            self.assertNotIn("sofa:waiting", released["labels"])
            self.assertNotIn("decision", meta)
            request = meta["impl"]["referee_request"]
            self.assertEqual(request["kind"], "risk_approval")
            self.assertEqual(request["resume"], "worktree")
            self.assertIn("Approve high risk for", request["reason"])
            self.assertIn("Rollback: revert commit", request["reason"])
            self.assertEqual(meta["impl"]["referee_rounds"], 1)
            from sofa.decisions import offers
            self.assertNotIn(task["id"], offers(store)["tasks"])


class OperationsPlannerEmissionTests(unittest.TestCase):
    def test_planner_emits_operations_planning_steps_outside_frozen_planning_order(self):
        from sofa import project_planner
        profile = {
            "project": "sofa",
            "processes": [{
                "name": "operations-planning", "in": "operations",
                "graph": "dedupe -> group-operations -> classify -> define-done",
                "out": "ready-for-implementation",
            }],
            "steps": {
                "dedupe": {"mechanism": "model", "skill": "identify-duplicates", "cost": "s"},
                "group-operations": {"mechanism": "model", "skill": "group-operations", "cost": "s"},
                "classify": {"mechanism": "model", "skill": "classify-work-items", "cost": "s"},
                "define-done": {"mechanism": "model", "skill": "define-done", "cost": "s"},
            },
            "scheduling": {"planning_order": []},
        }
        files = {f"x/{skill}/SKILL.md": Path(skill) for skill in
                 ("identify-duplicates", "group-operations", "classify-work-items", "define-done")}
        bindings = project_planner.Bindings(
            {"timeout": 60, "model": "planner"}, profile, files,
            {key: "v" for key in files}, "stamp", "sofa", "sofa")
        template = {"profile": "sofa", "processes": ["operations-planning"]}
        with mock.patch.object(project_planner, "bindings", return_value=bindings), \
                mock.patch.object(project_planner, "project_models", return_value={}):
            emitted = project_planner.steps(None, {"models": {}, "skills": {}}, template)
        for step in ("dedupe", "group-operations", "classify", "define-done"):
            spec = emitted["operations-planning." + step]
            self.assertEqual(spec["queue"], "operations")
            self.assertEqual(spec["cursor"], step)
            self.assertEqual(spec["process"], "operations-planning")
            self.assertNotIn("first", spec)


if __name__ == "__main__":
    unittest.main()
