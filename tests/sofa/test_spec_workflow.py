"""Regression guards for the spec workflow: load_profile, resolve_workflow,
approval_gates validation, and the untouched ktlo/merge-approval surfaces.

The spec profile artifacts (config/process/process.spec.yaml,
config/workflows/spec-driven.json) are created by the implement step; every
case here stays green on the protected tree and fails for the named wrong
change, so each criterion keeps exactly one registered guard.
"""
import unittest

from sofa.profile import load_profile, merge_overlay, validate_profile
from sofa.project_config import resolve_workflow


def _vocabulary():
    from pathlib import Path

    from sofa.profile import load_yaml

    root = Path(__file__).resolve().parents[2]
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        data = load_yaml((root / "config" / "process" / (name + ".yaml")).read_bytes())
        voc[name] = data["bands" if name == "estimate-bands" else "levels"]
    return voc


class SpecProfileLoadTests(unittest.TestCase):
    """C1 spec profile loads with approval_gates ['design', 'incremental-design']."""

    def test_spec_profile_loads_with_approval_gates(self):
        p, _ = load_profile(name="spec")
        self.assertEqual(p["project"], "sofa")
        self.assertEqual(p["approval_gates"], ["design", "incremental-design"])
        from sofa.profile import validate_profile
        broken = dict(p, approval_gates=["design", "not-a-step"])
        with self.assertRaises(ValueError):
            validate_profile(broken, _vocabulary())

    def test_sofa_profile_has_no_approval_gates_and_still_loads(self):
        p, _ = load_profile(name="sofa")
        self.assertNotIn("approval_gates", p)
        from sofa.profile import validate_profile
        broken = dict(p, approval_gates=["design"])
        with self.assertRaises(ValueError):
            validate_profile(broken, _vocabulary())

    def test_spec_workflow_resolves_profile_and_processes(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        resolved = resolve_workflow(root / "config" / "workflows" / "spec-driven.json")
        self.assertEqual(resolved["profile"], "spec")
        for proc in ("enhancement", "internal-defect", "imported-refactoring"):
            self.assertIn(proc, resolved["processes"])

    def test_spec_defect_and_refactoring_graphs_carry_gates(self):
        p, _ = load_profile(name="spec")
        defect = next(proc for proc in p["processes"] if proc["name"] == "internal-defect")
        self.assertEqual(
            [s.strip() for s in defect["graph"].split("->")],
            ["reproduce", "bisect-blame", "diagnostic-coverage", "group-defect-themes",
             "classify", "incremental-design", "define-done", "plan-tasks"])
        refactoring = next(proc for proc in p["processes"] if proc["name"] == "imported-refactoring")
        self.assertEqual(
            [s.strip() for s in refactoring["graph"].split("->")],
            ["classify-indirect", "incremental-design", "define-done", "plan-tasks"])
        for step in ("group-defect-themes", "incremental-design"):
            self.assertIn(step, p["steps"])

    def test_spec_ktlo_graph_matches_sofa_and_gates_exclude_ktlo_steps(self):
        spec, _ = load_profile(name="spec")
        sofa, _ = load_profile(name="sofa")
        ktlo_spec = next(proc for proc in spec["processes"] if proc["name"] == "imported-ktlo")
        ktlo_sofa = next(proc for proc in sofa["processes"] if proc["name"] == "imported-ktlo")
        self.assertEqual(ktlo_spec["graph"], ktlo_sofa["graph"])
        self.assertEqual(spec["steps"]["assess-finding"], sofa["steps"]["assess-finding"])
        self.assertEqual(spec["steps"]["classify-indirect"], sofa["steps"]["classify-indirect"])
        for step in ("assess-finding", "classify-indirect"):
            self.assertNotIn(step, spec["approval_gates"])

    def test_spec_profile_pins_before_merge_human_gate(self):
        p, _ = load_profile(name="spec")
        proc = next(proc for proc in p["processes"] if proc["name"] == "validate-and-merge")
        self.assertEqual(proc.get("before_merge"), "human-gate")

    @staticmethod
    def _base():
        """A minimal well-formed base: enough shape for the overlay merge to index."""
        return {"processes": [{"name": "implement", "graph": "implement"}], "steps": {"implement": {}}}

    def test_spec_enhancement_graph_matches_sofa_and_keeps_design_before_classify(self):
        """The overlay overrides no enhancement process, so the merged spec enhancement graph is
        sofa's and keeps design before classify (config/process/process.sofa.yaml:269)."""
        spec, _ = load_profile(name="spec")
        sofa, _ = load_profile(name="sofa")
        spec_enh = next(proc for proc in spec["processes"] if proc["name"] == "enhancement")
        sofa_enh = next(proc for proc in sofa["processes"] if proc["name"] == "enhancement")
        self.assertEqual(spec_enh["graph"], sofa_enh["graph"])
        order = [s.strip() for s in spec_enh["graph"].split("->")]
        self.assertIn("design", order)
        self.assertIn("classify", order)
        self.assertLess(order.index("design"), order.index("classify"))

    def test_spec_overlay_merge_refuses_a_malformed_base_by_name(self):
        """The merge indexes the base, so a base without process names/graphs or without `steps`
        is refused by name, not as a bare KeyError or TypeError."""
        merged = merge_overlay(self._base(),
                               {"base": "sofa", "steps": {"incremental-design": {"skill": "design"}}})
        self.assertEqual(merged["base"], "sofa")
        self.assertIn("incremental-design", merged["steps"])
        for broken in ({"processes": [{"graph": "implement"}], "steps": {}},
                       {"processes": [{"name": "implement"}], "steps": {}},
                       {"processes": [], "steps": {}},
                       {"processes": [{"name": "implement", "graph": "implement"}]},
                       {"processes": "implement", "steps": {}}):
            with self.subTest(broken=broken):
                with self.assertRaisesRegex(ValueError, "spec base profile is malformed"):
                    merge_overlay(broken, {"steps": {}})

    def test_spec_overlay_merge_refuses_a_malformed_overlay_by_name(self):
        """A malformed overlay fails with a named refusal and never half-merges."""
        for overlay, message in (({"processes": [{"name": "nosuch"}], "steps": {}},
                                 "spec profile names an unknown process"),
                                ({"steps": ["incremental-design"]}, "spec profile steps must be a mapping"),
                                ({"processes": "internal-defect", "steps": {}},
                                 "spec profile processes must be a list")):
            with self.subTest(overlay=overlay):
                with self.assertRaisesRegex(ValueError, message):
                    merge_overlay(self._base(), overlay)

    def test_spec_approval_gate_rejection_branches(self):
        """Every approval_gates rejection branch is pinned: duplicate, non-list, empty, non-string,
        undeclared step, and a base-less profile that declares the key."""
        p, _ = load_profile(name="spec")
        voc = _vocabulary()
        for gates in (["design", "design"], "design", [], [""], [1], ["design", "not-a-step"]):
            with self.subTest(gates=gates):
                with self.assertRaises(ValueError):
                    validate_profile(dict(p, approval_gates=gates), voc)
        sofa, _ = load_profile(name="sofa")
        with self.assertRaises(ValueError):
            validate_profile(dict(sofa, approval_gates=["design"]), voc)


class SpecInitBindingTests(unittest.TestCase):
    """C4/C13 guards: `sofa init` binds the spec workflow and names it.

    Mocked prompts follow tests/sofa/test_profile.py:136-170. At the
    protection base both cases fail: the spec choice is refused with
    `workflow must be sofa, chufu or none` before any prompt, so each
    guard fails for its named wrong change and passes once init binds
    spec.
    """

    def test_init_binds_spec(self):
        """C4-init-binds-spec: `initialize_config(repo, "spec")` writes
        cfg['workflow']=='spec-driven.json', resolves
        template['profile']=='spec' and materialises .sofa/spec-driven.json.
        Wrong change: init refusing the spec choice instead of binding it
        (the base ValueError at src/sofa/project_config.py:457-459)."""
        import contextlib
        import io
        import tempfile
        from pathlib import Path
        from unittest import mock

        from sofa.project_config import initialize_config, load_workflow

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            answers = ["http://127.0.0.1:8080/v1", "1", "owner", "120", "15", "20", "20", "yes"]
            with mock.patch.dict("os.environ", {"HOME": str(home), "XDG_STATE_HOME": str(home / "state")}), \
                    mock.patch("sofa.project_config.shutil.which", return_value="/usr/bin/opencode"), \
                    mock.patch("sofa.project_config.model_inventory", return_value={"test-model": {}}), \
                    mock.patch("sofa.project_config.prompt", side_effect=answers):
                with contextlib.redirect_stdout(io.StringIO()):
                    initialize_config(repo, "spec")
            cfg, template, _shared = load_workflow(repo)
            self.assertEqual(cfg["workflow"], "spec-driven.json")
            self.assertEqual(template["profile"], "spec")
            self.assertTrue((repo / ".sofa" / "spec-driven.json").is_file())

    def test_init_refusal_and_prompt_list_spec_with_display_names(self):
        """C13-display-names: the runtime init prompt names sofa as
        `Lights-out Software Factory` and spec as
        `Specification driven development`, each doc file carries each name
        on its own, WORKFLOW_CHOICES is exactly chufu/sofa/spec, and the
        refusal message lists sofa, spec, chufu, none. Wrong change:
        dropping a display name from the runtime prompt, renaming a
        WORKFLOW_CHOICES key, or keeping the old prompt and refusal that
        omit spec."""
        import tempfile
        from pathlib import Path
        from unittest import mock

        from sofa.project_config import initialize_config

        root = Path(__file__).resolve().parents[2]
        # Each doc file is read on its own: the earlier union assertion let a name that
        # survived in one file satisfy the check for the other.
        readme = (root / "README.md").read_text(encoding="utf-8")
        requirements = (root / "docs" / "design" / "requirements.md").read_text(encoding="utf-8")
        for name, text in (("README.md", readme),
                           ("docs/design/requirements.md", requirements)):
            with self.subTest(doc=name):
                self.assertIn("Lights-out Software Factory", text)
                self.assertIn("Specification driven development", text)
        # The key set is the contract the prompt and the refusal name; the refusal text is
        # a literal, so a renamed or dropped key would leave the message assertion green.
        from sofa.project_config import WORKFLOW_CHOICES
        self.assertEqual(sorted(WORKFLOW_CHOICES), ["chufu", "sofa", "spec"])
        # The prompt only fires on a tty, so isatty is forced and the prompt is captured:
        # the assertion reads the text a real `sofa init` shows, not a module substring.
        with tempfile.TemporaryDirectory() as tmp:
            repo, home = Path(tmp) / "repo", Path(tmp) / "home"
            repo.mkdir()
            home.mkdir()
            with mock.patch.dict("os.environ", {"HOME": str(home),
                                                "XDG_STATE_HOME": str(home / "state")}), \
                    mock.patch("sys.stdin", mock.Mock(isatty=lambda: True)), \
                    mock.patch("sofa.project_config.prompt", side_effect=["none"]) as asked:
                initialize_config(repo, None)
        asked_once, = asked.call_args_list
        workflow_prompt = asked_once.args[0]
        self.assertIn("Lights-out Software Factory", workflow_prompt)
        self.assertIn("Specification driven development", workflow_prompt)
        with tempfile.TemporaryDirectory() as tmp:
            repo, home = Path(tmp) / "repo", Path(tmp) / "home"
            repo.mkdir()
            home.mkdir()
            with mock.patch.dict("os.environ", {"HOME": str(home), "XDG_STATE_HOME": str(home / "state")}):  
                with self.assertRaisesRegex(ValueError,
                                            r"workflow must be sofa, spec, chufu or none"):
                    initialize_config(repo, "bogus")


class SpecDesignGateTests(unittest.TestCase):
    """C5-design-gate-holds guard: a settled gated step holds at human-gate.

    project() runs against an in-memory item whose pin policy carries the
    spec profile's approval_gates. At the protection base the settled design
    advances straight to the next graph step (src/sofa/planning.py:783), so
    this case fails there and passes once planning opens the hold decision.
    """

    def test_design_gate_holds(self):
        """C5-design-gate-holds: a settled design under the spec pin gives
        next_step human-gate, one hold decision with the design text as
        question, resume classify (enhancement) / define-done
        (incremental-design), revisit design, sofa:waiting and no
        ready-for-implementation label; and design_revisions stays
        runner-owned, so the hold gate's writeback never changes the next
        step's planning-input digest."""
        import tempfile
        from pathlib import Path
        from unittest import mock

        from sofa.planning import RUNNER_OWNED, planning_input, project

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "ws"
            (workspace / ".sofa").mkdir(parents=True)

            class GateStore:
                def __init__(self, item):
                    self.item, self.workspace = item, workspace

                def issue(self, iid):
                    return self.item

                def update(self, iid, **kwargs):
                    if kwargs.get("metadata") is not None:
                        self.item["metadata"] = kwargs["metadata"]
                    add, remove = kwargs.get("add") or [], kwargs.get("remove") or []
                    labels = [l for l in self.item.get("labels", []) if l not in remove]
                    self.item["labels"] = labels + [l for l in add if l not in labels]

            def make_item(step, queue, work_class):
                return {
                    "id": "sofa-test-design-gate", "title": "design hold gate",
                    "description": "guard", "status": "in_progress",
                    "assignee": "actor-1",
                    "labels": ["sofa:step-pending", "sofa:q-" + queue,
                               "sofa:next-" + step],
                    "metadata": {"sofa": {
                        "schema_version": 1, "work_class": work_class,
                        "source": {"path": "TODO.md", "revision": "0" * 40,
                                   "entry_sha256": "0" * 64},
                        "next_step": step}},
                }

            gates = load_profile(name="spec")[0]["approval_gates"]

            def settle(step, next_step, process, queue, work_class,
                       design="Hold until the operator approves this design.", decisions=()):
                item = make_item(step, queue, work_class)
                if decisions:
                    item["metadata"]["sofa"]["decisions"] = list(decisions)
                pin = {"step": step, "next": next_step, "queue": queue,
                       "process": process, "version": "v1-guard",
                       "policy": {"approval_gates": gates}}
                with mock.patch("sofa.decisions.open_decision") as opener:
                    project(GateStore(item), item["id"], "run-1", "actor-1",
                            "trace-1", pin, {"design": design})
                return item, design, opener

            def revisit_recorded(m, call, step):
                # The persisted decision record is what the approved-decision
                # suppression predicate reads, so pin it directly; no metadata
                # fallback can leave a dropped revisit unseen.
                decision = m.get("decision")
                self.assertIsInstance(decision, dict)
                self.assertEqual(decision.get("revisit"), step)
                return decision["revisit"]

            def assert_held(item, design, opener, resume, step):
                m = item["metadata"]["sofa"]
                self.assertEqual(m["next_step"], "human-gate")
                self.assertIn("sofa:waiting", item["labels"])
                self.assertFalse(any("ready-for-implementation" in label
                                     for label in item["labels"]))
                opener.assert_called_once()
                call = opener.call_args
                self.assertIn(design, call.args[3])
                self.assertEqual(call.args[6], resume)
                return revisit_recorded(m, call, step)

            item, design, opener = settle("design", "classify", "enhancement",
                                          "enhancements", "enhancement")
            self.assertEqual(assert_held(item, design, opener, "classify",
                                         "design"), "design")

            item, design, opener = settle("incremental-design", "define-done",
                                          "internal-defect", "defects", "defect")
            self.assertEqual(assert_held(item, design, opener, "define-done",
                                         "incremental-design"), "incremental-design")

            item, _design, opener = settle("design", "classify", "enhancement",
                                           "enhancements", "enhancement",
                                           design={"chosen": "normalize object designs",
                                                   "rejected": ["skip the gate"]})
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "human-gate")
            self.assertIn("sofa:waiting", item["labels"])
            self.assertFalse(any("ready-for-implementation" in label for label in item["labels"]))
            opener.assert_called_once()
            self.assertIn("chosen: normalize object designs", opener.call_args.args[3])
            self.assertEqual(opener.call_args.args[6], "classify")
            self.assertEqual(m["decision"]["revisit"], "design")

            item, _design, opener = settle("design", "classify", "enhancement",
                                           "enhancements", "enhancement", design="   ")
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "parked")
            self.assertIn("sofa:q-failed-work", item["labels"])
            self.assertIn("without design text", m["park_reason"])
            opener.assert_not_called()

            item, _design, opener = settle("design", "classify", "enhancement",
                                           "enhancements", "enhancement",
                                           decisions=[{"state": "approved", "revisit": "design",
                                                       "question": "approved earlier"}])
            m = item["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "classify")
            self.assertNotIn("sofa:waiting", item["labels"])
            opener.assert_not_called()

        meta = {"source": {"path": "TODO.md", "revision": "0" * 40},
                "design_revisions": {"design": "a" * 40}, "step_runs": ["t"]}
        self.assertNotIn("design_revisions", planning_input(meta))
        self.assertIn("design_revisions", RUNNER_OWNED)


class ReviseActionTests(unittest.TestCase):
    """Guards for the revise gate action and the operator.design_revision_limit cap.

    The revise cases fail on the protected tree (the base refuses 'revise' as a
    wrong action at src/sofa/decisions.py:63) and pin the promised contract,
    never the current output. test_denied_still_parks is green before and after
    the change: it pins the old gate actions the change must not disturb.
    """

    def _hold(self, queue, resume, policy, extra=None, revisit="design", record_limit=None):
        """A waiter held at human-gate by a design hold; revisit=None builds a legacy gate."""
        import tempfile
        from pathlib import Path

        from sofa.decisions import open_decision
        from sofa.planning import persist
        from sofa.storage import Store

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        (repo / ".sofa").mkdir()
        store = Store(repo)
        created = store.create(title="design hold", description="guard",
                               issue_type="chore", metadata={"sofa": {}})
        item = store.issue(created["id"])
        open_decision(store, item, "run-1", "Tighten the design?", policy, queue, resume)
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        if revisit is not None:
            item["metadata"]["sofa"]["decision"]["revisit"] = revisit
        if extra:
            item["metadata"]["sofa"].update(extra)
        if record_limit is not None:
            item["metadata"]["sofa"]["decision"]["design_revision_limit"] = record_limit
        persist(store, item, add=["sofa:waiting"])
        gate_id = store.issue(created["id"])["metadata"]["sofa"]["decision"]["id"]
        return store, created["id"], gate_id

    def test_revise_reruns_design(self):
        """C6-revise-reruns-design: decide(..., 'revise', owner, 'tighten X') on a
        waiting design hold gives next_step=='design', operator_answer==
        'tighten X', design_revisions==1, the sofa:next-design and queue labels,
        and closes the native gate with a reason prefixed 'revise:'. Wrong
        change: revise refused as a wrong action, a resume to the old next step
        instead of the revisit step, a dropped answer or count, or a close
        reason without the revise prefix."""
        import json

        from sofa.decisions import decide

        policy = {"owner": "operator", "gate_seconds": 3600, "design_revision_limit": 5}
        store, waiter, gate_id = self._hold("ready-for-implementation", "classify",
                                            policy, extra={"design_revision_limit": 5})

        out = decide(store, waiter, gate_id, "revise", "operator", "tighten X")

        self.assertEqual(out["state"], "revise")
        after = store.issue(waiter)
        m = after["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "design")
        self.assertEqual(m["operator_answer"], "tighten X")
        self.assertEqual(m["design_revisions"], 1)
        self.assertIn("sofa:next-design", after["labels"])
        self.assertIn("sofa:q-ready-for-implementation", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        closed = store.issue(gate_id)
        self.assertEqual(closed["status"], "closed")
        self.assertIn("revise: tighten X", json.dumps(closed, default=str))

    def test_revise_cap_parks_on_decision_record(self):
        """C7-revise-cap-parks: a cap carried only on the decision record parks
        the revise answer to failed-work with a reason and opens no further gate.
        Wrong change: the cap ignored so design re-runs past the limit."""
        from sofa.decisions import decide

        policy = {"owner": "operator", "gate_seconds": 3600}
        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify", policy,
            extra={"design_revisions": 1}, record_limit=1)

        decide(store, waiter, gate_id, "revise", "operator", "again")

        after = store.issue(waiter)
        m = after["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "parked")
        self.assertTrue(m.get("park_reason"))
        self.assertIn("sofa:q-failed-work", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertNotIn("sofa:next-design", after["labels"])
        self.assertFalse([g for g in store.gates_for(waiter) if g.get("status") == "open"])
        self.assertEqual(store.issue(gate_id)["status"], "closed")

    def test_revise_cap_parks_on_waiter_metadata(self):
        """C7-revise-cap-parks: a cap carried only on the waiter metadata parks
        the revise answer to failed-work with a reason and opens no further gate.
        Wrong change: the metadata transport ignored, so design re-runs."""
        from sofa.decisions import decide

        policy = {"owner": "operator", "gate_seconds": 3600}
        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify", policy,
            extra={"design_revision_limit": 1, "design_revisions": 1})

        decide(store, waiter, gate_id, "revise", "operator", "again")

        after = store.issue(waiter)
        m = after["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "parked")
        self.assertTrue(m.get("park_reason"))
        self.assertIn("sofa:q-failed-work", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertNotIn("sofa:next-design", after["labels"])
        self.assertFalse([g for g in store.gates_for(waiter) if g.get("status") == "open"])
        self.assertEqual(store.issue(gate_id)["status"], "closed")

    def test_revise_cap_parks_from_the_resolved_gate_policy(self):
        """C7-revise-cap-parks, production transport: the cap frozen into the gate
        policy is written onto the decision record by open_decision, so a real
        design gate binds without hand-seeding either transport. Wrong change:
        open_decision drops design_revision_limit from the record, leaving every
        production revise uncapped and this case waiting instead of parked."""
        from sofa.decisions import decide

        policy = {"owner": "operator", "gate_seconds": 3600, "design_revision_limit": 1}
        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify", policy,
            extra={"design_revisions": 1})
        record = store.issue(waiter)["metadata"]["sofa"]["decision"]
        self.assertEqual(record["design_revision_limit"], 1)

        decide(store, waiter, gate_id, "revise", "operator", "again")

        m = store.issue(waiter)["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "parked")
        self.assertIn("design revision limit 1", m["park_reason"])
        self.assertIn("sofa:q-failed-work", store.issue(waiter)["labels"])
        self.assertEqual(store.issue(gate_id)["status"], "closed")

    def test_revise_counter_survives_runner_design_write(self):
        """C7-revise-cap-parks follow-up: the spent count survives the runner's
        design_revisions write between two revises, so the next revise still
        parks at the limit instead of the runner's digest mapping resetting it."""
        from sofa.decisions import decide, open_decision
        from sofa.planning import persist

        policy = {"owner": "operator", "gate_seconds": 3600, "design_revision_limit": 1}
        store, waiter, gate_id = self._hold("ready-for-implementation", "classify", policy)
        decide(store, waiter, gate_id, "revise", "operator", "first")
        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["design_revision_count"], 1)

        after["metadata"]["sofa"]["design_revisions"] = {"design": "a" * 40}
        after["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(store, after, "run-2", "Tighten the design?", policy,
                      "ready-for-implementation", "classify")
        after["metadata"]["sofa"]["decision"]["revisit"] = "design"
        persist(store, after, add=["sofa:waiting"])
        after = store.issue(waiter)
        gate2 = store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]

        decide(store, waiter, gate2, "revise", "operator", "second")

        m = store.issue(waiter)["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "parked")
        self.assertIn("design revision limit 1", m["park_reason"])

    def test_revise_refuses_legacy_gate_without_revisit(self):
        """A gate opened before the revise action carries no revisit and must
        refuse 'revise' as a wrong action, leaving its metadata, labels and open
        gate unchanged, so a legacy waiter is never sent back to an arbitrary step."""
        from diwan import Refused
        from sofa.decisions import decide

        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify",
            {"owner": "operator", "gate_seconds": 3600}, revisit=None)
        before = store.issue(waiter)
        labels = list(before["labels"])

        with self.assertRaisesRegex(Refused, "wrong gate or action"):
            decide(store, waiter, gate_id, "revise", "operator", "redo")

        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "human-gate")
        self.assertEqual(sorted(after["labels"]), sorted(labels))
        self.assertEqual(store.issue(gate_id)["status"], "open")

    def test_revise_refuses_invalid_revisit_name(self):
        """A record revisit that is not a plain lower-case step name refuses by
        name and mutates nothing, so a corrupt value cannot steer the runner."""
        from diwan import Refused
        from sofa.decisions import decide

        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify",
            {"owner": "operator", "gate_seconds": 3600}, revisit="Design")
        before = store.issue(waiter)
        labels = list(before["labels"])

        with self.assertRaisesRegex(Refused, "revisit step is not a step name"):
            decide(store, waiter, gate_id, "revise", "operator", "redo")

        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "human-gate")
        self.assertEqual(sorted(after["labels"]), sorted(labels))
        self.assertEqual(store.issue(gate_id)["status"], "open")

    def test_revise_refuses_invalid_record_limit(self):
        """A present non-positive decision-record cap refuses by name and
        mutates nothing, so a mistyped cap cannot silently lift itself."""
        from diwan import Refused
        from sofa.decisions import decide

        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "classify",
            {"owner": "operator", "gate_seconds": 3600},
            extra={"design_revisions": 1}, record_limit=0)
        before = store.issue(waiter)
        labels = list(before["labels"])

        with self.assertRaisesRegex(Refused, "invalid design revision limit"):
            decide(store, waiter, gate_id, "revise", "operator", "redo")

        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "human-gate")
        self.assertEqual(sorted(after["labels"]), sorted(labels))
        self.assertEqual(store.issue(gate_id)["status"], "open")

    def test_denied_still_parks(self):
        """C8-old-gate-actions-replay: 'denied' still parks to failed-work with
        the answer as the reason and closes the native gate, exactly as before
        the revise action exists. Green on the protected tree and at head."""
        from sofa.decisions import decide

        store, waiter, gate_id = self._hold(
            "ready-for-implementation", "worktree",
            {"owner": "operator", "gate_seconds": 3600})

        out = decide(store, waiter, gate_id, "denied", "operator", "no")

        self.assertEqual(out["state"], "denied")
        after = store.issue(waiter)
        m = after["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "parked")
        self.assertEqual(m["park_reason"], "no")
        self.assertIn("sofa:q-failed-work", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(store.issue(gate_id)["status"], "closed")

    def test_cli_decide_accepts_revise(self):
        """The decide subcommand's action choices accept 'revise' (promised at
        src/sofa/decisions.py:319). Wrong change: the CLI still refusing
        'revise', so a design gate cannot be answered from the command line."""
        import sys
        from unittest import mock

        from sofa.decisions import main

        argv = ["sofa-decisions", "--workspace", "w", "--endpoint", "e",
                "--token-file", "t", "decide", "--item", "i", "--gate", "g",
                "--actor", "a", "--answer", "x", "revise"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch("sofa.decisions.Store", side_effect=OSError("parsed")):
            with self.assertRaises(OSError):
                main()

    def test_design_revision_limit_is_accepted_and_validated(self):
        """operator.design_revision_limit is an accepted operator binding with a
        positive-integer check (src/sofa/operator.py:10-13,129-130). Wrong
        change: the binding dropped from the accepted set (an unknown-operator-
        key refusal) or the validation branch missing (invalid values pass)."""
        from sofa.operator import blockers

        errors = blockers({}, {"design_revision_limit": 2}, {})
        self.assertNotIn("unknown operator.design_revision_limit", errors)
        errors = blockers({}, {"design_revision_limit": 0}, {})
        self.assertIn("invalid operator.design_revision_limit", errors)

    def test_operator_example_documents_design_revision_limit(self):
        """The documented operator knob (config/operator.example.yaml:39) names
        design_revision_limit. Wrong change: the example operator file omitting
        the binding, leaving the cap undocumented for operators."""
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        example = (root / "config" / "operator.example.yaml").read_text(encoding="utf-8")
        self.assertIn("design_revision_limit", example)


if __name__ == "__main__":
    unittest.main()
