"""The implementation worker: edit application, model routing, the step machine's cursor projection."""
import ast
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import (ORDER, QUEUE, Worker, apply_edits, budget_note, canonical_guard_criterion,
                            dedupe_guards, edit_in_scope,
                            guard_cases, guard_edits, guard_gaps, guard_only_failures, integrity_verdict,
                            line_excerpt,
                            next_step, normalized_verdict, output_cap, reproduction_verdict, safe_path,
                            validate_model_output, verdict_of)
from diwan import Refused
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.runner import result

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)


class FakeStore:
    def __init__(self):
        self.calls = []

    def update(self, item, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        self.calls.append({"item": item, "add": sorted(add), "remove": sorted(remove), "set": set or {}})
        return {"id": item}

    def close(self, item, reason=None):
        self.calls.append({"op": "close", "item": item, "reason": reason})
        return {"id": item, "status": "closed"}


def worker(store=None):
    return Worker(".", ".", store or FakeStore(), None, OP, {}, {}, {}, "stamp", "step.jsonl", None)


def task(next_step="worktree", labels=None):
    return {"id": "sofa-1", "labels": labels or ["sofa:q-" + QUEUE],
            "metadata": {"sofa": {"next_step": next_step, "done_criteria": []}}}


class EditTests(unittest.TestCase):
    def test_safe_path_rejects_traversal_and_absolute(self):
        self.assertEqual(safe_path("sofa/implement.py"), "sofa/implement.py")
        self.assertEqual(safe_path(".sofa/memory/note.md"), ".sofa/memory/note.md")
        self.assertEqual(safe_path(".github/workflows/ci.yml"), ".github/workflows/ci.yml")
        for bad in ("/etc/passwd", "../x", "a/../../b", "sofa/../x", ".git/config", "a/.git/x", ""):
            with self.assertRaises(Refused):
                safe_path(bad)

    def test_guard_criterion_prefix_maps_to_the_declared_criterion_id(self):
        done = [{"id": "c1"}, {"id": "c11"}]
        self.assertEqual(canonical_guard_criterion("c11 rule present: flag", done), "c11")
        self.assertEqual(canonical_guard_criterion("c11", done), "c11")
        self.assertEqual(canonical_guard_criterion("c1: extra", done), "c1")
        self.assertEqual(canonical_guard_criterion("c110 extra", done), "c110 extra")
        self.assertEqual(canonical_guard_criterion("unrelated", done), "unrelated")

    def test_apply_edits_creates_and_replaces_exactly_once(self):
        self.assertEqual(apply_edits({}, [{"path": "tests/test_x.py", "old": "", "new": "x = 1\n"}]),
                         {"tests/test_x.py": "x = 1\n"})
        updated = apply_edits({"a.py": "def f():\n    return 1\n"},
                              [{"path": "a.py", "old": "return 1", "new": "return 2"}])
        self.assertEqual(updated["a.py"], "def f():\n    return 2\n")

    def test_apply_edits_applies_several_edits_to_one_file_in_order(self):
        out = apply_edits({"a.py": "one\ntwo\n"},
                          [{"path": "a.py", "old": "one", "new": "1"},
                           {"path": "a.py", "old": "two", "new": "2"}])
        self.assertEqual(out["a.py"], "1\n2\n")

    def test_apply_edits_rejects_ambiguous_overwrite_and_secret(self):
        with self.assertRaises(Refused):                     # old appears twice
            apply_edits({"a.py": "x\nx\n"}, [{"path": "a.py", "old": "x", "new": "y"}])
        with self.assertRaises(Refused):                     # old empty over an existing file
            apply_edits({"a.py": "x\n"}, [{"path": "a.py", "old": "", "new": "y"}])
        with self.assertRaises(Refused):                     # a secret in the new text
            apply_edits({}, [{"path": "a.py", "old": "", "new": "sk-or-v1-" + "a" * 20}])
        with self.assertRaises(Refused):                     # a repeated path
            apply_edits({}, [{"path": "a.py", "old": "", "new": "1"},
                             {"path": "a.py", "old": "", "new": "2"}])

    def test_a_mutation_may_replace_every_occurrence(self):
        # A deliberate wrong change is well defined for a token the source uses twice (an env var set on one
        # line and read on another), so a mutation replaces every occurrence instead of being refused.
        out = apply_edits({"a.py": 'k = "SOFA_MAX_WORKERS"\nenv.get("SOFA_MAX_WORKERS")\n'},
                          [{"path": "a.py", "old": "SOFA_MAX_WORKERS", "new": "SOFA_MAX_WORKERS_UNREAD"}],
                          allow_ambiguous=True)
        self.assertEqual(out["a.py"].count("SOFA_MAX_WORKERS_UNREAD"), 2)
        with self.assertRaises(Refused):                     # still refused when the token is absent
            apply_edits({"a.py": "y\n"}, [{"path": "a.py", "old": "x", "new": "z"}], allow_ambiguous=True)

    def test_apply_edits_treats_a_re_declared_identical_file_as_a_noop(self):
        # A rework that echoes the same new guard file must not be refused; a different body still is.
        files = {"tests/a.py": "same\n"}
        self.assertEqual(apply_edits(files, [{"path": "tests/a.py", "old": "", "new": "same\n"}]), files)
        with self.assertRaises(Refused):
            apply_edits(files, [{"path": "tests/a.py", "old": "", "new": "other\n"}])

    def test_guard_edits_stay_in_the_test_tree(self):
        guard_edits([{"path": "tests/test_x.py", "old": "", "new": "x"}])
        guard_edits([{"path": "tests/test_x.py", "old": "a", "new": "b"}])   # a new case in an existing module
        for bad in ([{"path": "sofa/x.py", "old": "", "new": "x"}],
                    [{"path": "sofa/runner.py", "old": "a", "new": "b"}]):
            with self.assertRaises(Refused):
                guard_edits(bad)
        # Guards-mode protection (commit_edits guards=True) refuses an edit that touches an existing src path
        # even when the task declares that path a touchpoint: protection may only add new tests (delivery.py).
        from sofa.delivery import commit_edits

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=str(tree), check=True, capture_output=True)
            (tree / "src" / "sofa").mkdir(parents=True)
            (tree / "src" / "sofa" / "delivery.py").write_text("KEEP = 1\n", encoding="utf-8")
            for args in (["add", "-A"],
                         ["-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", "base"]):
                subprocess.run(["git", *args], cwd=str(tree), check=True, capture_output=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(tree), check=True,
                                  capture_output=True, text=True).stdout.strip()
            with self.assertRaises(Refused):
                commit_edits(tree, head, [{"path": "src/sofa/delivery.py", "old": "KEEP = 1", "new": "KEEP = 2"}],
                             ["src/sofa/delivery.py"], guards=True)


class GuardPendingTests(unittest.TestCase):
    def test_only_the_added_guards_own_failures_are_a_pending_guard(self):
        # A guard for an artifact the change creates (a new module, a new document) is red until implement.
        # Its own cases failing is that pending sensor; any other failure is a genuinely wrong edit.
        report = {"checks": [{"name": "unit-tests",
                              "failures": ["test_c1_pins_contract", "tests.sofa.test_dashboard_design_doc"]}]}
        guards = [{"case": "sofa.test_dashboard_design_doc.DashboardGuard.test_c1_pins_contract",
                   "path": "tests/sofa/test_dashboard_design_doc.py"}]
        self.assertTrue(guard_only_failures(report, guards))
        self.assertFalse(guard_only_failures(
            {"checks": [{"name": "unit-tests", "failures": ["test_unrelated"]}]}, guards))
        self.assertFalse(guard_only_failures({"checks": [{"name": "unit-tests", "failures": []}]}, guards))
        self.assertFalse(guard_only_failures(report, []))   # no declared guard, nothing to keep

    def test_guards_are_deduped_by_case_keeping_the_first(self):
        # A model shown the existing guards echoes them back with the new ones; a duplicate whose mutation is
        # stale would fail its proof and loop the step, so one declaration per case is kept.
        guards = [{"case": "tests.a.Guard.test_x", "mutation": {"path": "p", "old": "a", "new": "b"}},
                  {"case": "tests.a.Guard.test_y"},
                  {"case": "tests.a.Guard.test_x", "mutation": {"path": "p", "old": "stale", "new": "z"}},
                  {"case": "tests.a.Guard.test_y"}]
        kept = dedupe_guards(guards)
        self.assertEqual([g["case"] for g in kept], ["tests.a.Guard.test_x", "tests.a.Guard.test_y"])
        self.assertEqual(kept[0]["mutation"]["old"], "a")   # the first declaration wins


class ProtectContractTests(unittest.TestCase):
    """D1 touchpoint: the protect-tests contract must state the permitted set."""

    def test_the_protect_tests_contract_states_the_permitted_set(self):
        # D1: the protect-tests sentence must itself name the permitted set, so the implementer
        # cannot read 'permitted' from some other contract and edit a file it was never given.
        sentence = DELIVERY_CONTRACTS["protect-tests"]
        self.assertIn("declared touchpoints", sentence)
        self.assertIn("new-test allowance", sentence)
        # commit_edits now also permits rewriting an existing test-tree path the task declared as a guard, so
        # the contract the protection step reads must state the widened set: an understated permission makes
        # that step refuse a legitimate repair turn.
        self.assertIn("as a guard for a criterion", sentence)
        self.assertIn("rewritten in place", sentence)


class GuardRepairWiringTests(unittest.TestCase):
    """The protect-tests step must hand its validated declared guards to commit_edits.

    The unit cases pin commit_edits and guard_repair_paths separately; this one pins the wiring between
    them and the delivery-level refusal, so dropping the keyword, re-sourcing it, or letting a non-guards
    caller inherit the repair set turns the suite red here instead of surfacing later as an operational
    refusal in a real repair turn.
    """

    def test_the_delivery_call_site_hands_the_validated_guards_to_commit_edits(self):
        import sofa.delivery
        source = Path(sofa.delivery.__file__).read_text(encoding="utf-8")
        # The wired call wraps across two lines at head, so pin it on whitespace-normalized
        # text: a single-line needle breaks on formatting alone and then senses nothing.
        flat = " ".join(source.split())
        self.assertIn("guards=True, guard_paths=guard_repair_paths(guards)", flat)
        self.assertIn("expanded=expanded_paths)", flat)                # scope expansions still forwarded
        self.assertIn("commit_edits(tree, head, edits, scope)", flat)   # implement stays blocked
        # The repair set is computed from the validated guard declarations, never from a model-declared
        # production path, and the delivery pre-check consults that same set before applying edits.
        self.assertIn("repairable = guard_repair_paths(", flat)
        self.assertIn("path not in repairable", flat)

    def test_the_wired_repair_rewrites_a_declared_guard_and_refuses_an_undeclared_edit(self):
        from sofa.delivery import commit_edits, guard_repair_paths

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests" / "sofa").mkdir(parents=True)
            (tree / "tests" / "sofa" / "test_declared.py").write_text("declared = 1\n", encoding="utf-8")
            for args in (["git", "init", "-q"], ["git", "add", "-A"],
                         ["git", "-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", "base"]):
                subprocess.run(args, cwd=str(tree), check=True, capture_output=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(tree), check=True,
                                  capture_output=True, text=True).stdout.strip()
            # Exactly what the protect-tests branch computes: only the test-tree guard is repairable, a
            # model-declared production path never widens the set.
            repair = guard_repair_paths([{"path": "tests/sofa/test_declared.py"},
                                         {"path": "src/sofa/delivery.py"}])
            self.assertEqual(repair, {"tests/sofa/test_declared.py"})
            rev = commit_edits(tree, head,
                               [{"path": "tests/sofa/test_declared.py", "old": "declared = 1",
                                 "new": "declared = 2"}], (),
                               guards=True, guard_paths=repair)
            blob = subprocess.run(["git", "show", rev + ":tests/sofa/test_declared.py"], cwd=str(tree),
                                  check=True, capture_output=True, text=True).stdout
            self.assertEqual(blob, "declared = 2\n")
            # A routine implement caller (no guards mode, no repair set) still cannot reach that existing
            # tests/ file at the delivery layer, not only in implement.py.
            with self.assertRaises(Refused):
                commit_edits(tree, rev,
                             [{"path": "tests/sofa/test_declared.py", "old": "declared = 2",
                               "new": "declared = 3"}], ())

    def test_the_delivery_protect_tests_step_commits_a_declared_guard_repair(self):
        import sofa.delivery as delivery_mod
        from sofa.delivery import Delivery, digest
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "work"
            tree.mkdir()
            (tree / "tests").mkdir()
            (tree / "tests" / "test_guard.py").write_text("declared = 1\n", encoding="utf-8")
            for args in (["git", "init", "-q"], ["git", "add", "-A"],
                         ["git", "-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", "base"]):
                subprocess.run(args, cwd=str(tree), check=True, capture_output=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(tree), check=True,
                                  capture_output=True, text=True).stdout.strip()
            state = root / "state"
            state.mkdir()
            task = {"id": "sofa-1", "title": "t", "description": "d", "status": "in_progress",
                    "assignee": Delivery.actor,
                    "labels": ["sofa:q-ready-for-implementation", "sofa:next-protect-tests"],
                    "metadata": {"sofa": {
                        "next_step": "protect-tests",
                        "done_criteria": [{"id": "c1", "kind": "checklist",
                                           "artifact": "tests/test_guard.py",
                                           "check": "x", "expected": "y"}],
                        "assessment": {"change_risk": "low"}, "parent": None,
                        "touchpoints": ["src/sofa/delivery.py"], "required_links": [], "impl": {}}}}
            m = task["metadata"]["sofa"]
            d = {"version": "v", "inputs": digest([m["done_criteria"], m["assessment"],
                                                   m["parent"], m["touchpoints"]]),
                 "base": head, "head": head, "workspace": tree.name, "round": 0, "history": [],
                 "perspectives": ["review-behavior"], "cap": 2, "reviewers": 1, "gate": False}
            m["delivery"] = d

            class _Store:
                def issue(self, iid):
                    return task

                def update(self, item, **kwargs):
                    return {"id": item}

            class _Cursor:
                def fetchone(self):
                    return (0,)

            class _Tx:
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def execute(self, *args, **kwargs):
                    return _Cursor()

            class _Ledger:
                def transaction(self):
                    return _Tx()

                def check_holds(self, db):
                    pass

                def active_event(self, db):
                    return None

            delivery = object.__new__(Delivery)
            delivery.state = state
            delivery.store = _Store()
            delivery.ledger = _Ledger()
            delivery.version = "v"
            delivery.rules = {"allow_crc_skip": False}
            delivery.bundles = {"implement": {"timeout": 30}}
            delivery.capacity = lambda: None
            reply = {"verdict": "protected-after-additions",
                     "guards": [{"criterion": "c1", "path": "tests/test_guard.py",
                                 "case": "tests.test_guard.GuardTests.test_declared",
                                 "wrong_change": "guard stays green", "evidence": "declared"}],
                     "edits": [{"path": "tests/test_guard.py", "old": "declared = 1",
                                "new": "declared = 2"}]}
            delivery.model = lambda name, task_, context, **kw: (reply, "run-1")
            report = {"passed": True, "checks": [{"name": "unit-tests", "exit": 0, "failures": []}],
                      "directory": str(root / "report")}
            with mock.patch.object(delivery_mod, "workspace", lambda state_, iid: tree), \
                    mock.patch.object(delivery_mod, "run_checks", lambda *a, **k: report), \
                    mock.patch.object(delivery_mod, "inventory_evidence",
                                      lambda report_: mock.Mock(cases=[])), \
                    mock.patch.object(delivery_mod, "prove_guards", lambda *a, **k: []):
                self.assertEqual(delivery._advance("sofa-1", None), "implement")
            blob = subprocess.run(["git", "show", d["head"] + ":tests/test_guard.py"], cwd=str(tree),
                                  check=True, capture_output=True, text=True).stdout
            self.assertEqual(blob, "declared = 2\n")


class TestInventoryTests(unittest.TestCase):
    def test_inventory_lists_real_cases_not_failed_placeholders(self):
        # A wrong discovery root imports tests/<pkg> as the package itself, so every module that imports the
        # package becomes a _FailedTest placeholder and protect-tests rejects every guard as unknown.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for d in ("src/sofa", "tests", "tests/sofa"):
                (tree / d).mkdir(parents=True)
                (tree / d / "__init__.py").write_text("", encoding="utf-8")
            (tree / "src" / "sofa" / "util.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            (tree / "tests" / "sofa" / "test_sample.py").write_text(
                "import unittest\nfrom sofa.util import f\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_f(self):\n        self.assertEqual(f(), 1)\n", encoding="utf-8")
            inventory = worker().test_inventory(tree)
            self.assertIn("tests.sofa.test_sample.SampleTests.test_f", inventory)
            self.assertFalse([i for i in inventory if "FailedTest" in i])

    def test_inventory_snippet_survives_a_bare_replay_without_sofa_tree_root(self):
        # The C3 artifact replays the collector snippet with only cwd and PYTHONPATH set, so run the
        # production snippet without SOFA_TREE_ROOT and assert the real collected cases come back: a
        # KeyError in the fallback would return an empty inventory that looks like parity.
        from unittest import mock

        import sofa.implement as impl
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for d in ("src/sofa", "tests", "tests/sofa"):
                (tree / d).mkdir(parents=True)
                (tree / d / "__init__.py").write_text("", encoding="utf-8")
            (tree / "src" / "sofa" / "util.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            (tree / "tests" / "sofa" / "test_sample.py").write_text(
                "import unittest\nfrom sofa.util import f\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_f(self):\n        self.assertEqual(f(), 1)\n", encoding="utf-8")
            real_run = subprocess.run

            def bare_run(cmd, **kwargs):
                env = dict(kwargs.get("env") or {})
                env.pop("SOFA_TREE_ROOT", None)
                return real_run(cmd, **dict(kwargs, env=env))

            with mock.patch.object(impl.subprocess, "run", bare_run):
                inventory = worker().test_inventory(tree)
            self.assertIn("tests.sofa.test_sample.SampleTests.test_f", inventory)
            self.assertFalse([i for i in inventory if "FailedTest" in i])

    def test_inventory_keeps_the_types_safe_str_src_join(self):
        # C6-build-clean: invoking the collector on a real tree exercises the ``src`` path join; a
        # Path/str slip (``root / "src"`` on a str) raises TypeError here and mypy reports the same
        # unsupported operand in src/sofa/implement.py.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for d in ("src/sofa", "tests", "tests/sofa"):
                (tree / d).mkdir(parents=True)
                (tree / d / "__init__.py").write_text("", encoding="utf-8")
            (tree / "src" / "sofa" / "util.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            (tree / "tests" / "sofa" / "test_sample.py").write_text(
                "import unittest\nfrom sofa.util import f\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_f(self):\n        self.assertEqual(f(), 1)\n", encoding="utf-8")
            inventory = worker().test_inventory(tree)
            self.assertIn("tests.sofa.test_sample.SampleTests.test_f", inventory)
            self.assertFalse([i for i in inventory if "FailedTest" in i])


    def test_inventory_revision_stamps_the_tree_head_and_keeps_the_ids(self):
        # C1: the collector records the revision it collected at. The stamp must equal the tree's own
        # `git rev-parse HEAD`, a directory outside any git repo must yield the empty string without
        # raising, and test_inventory keeps returning the case ids unchanged (a list, not a folded pair).
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tree = base / "tree"
            (tree / "src" / "sofa").mkdir(parents=True)
            (tree / "tests").mkdir()
            for d in ("src/sofa", "tests"):
                (tree / d / "__init__.py").write_text("", encoding="utf-8")
            (tree / "src" / "sofa" / "util.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            (tree / "tests" / "test_sample.py").write_text(
                "import unittest\nfrom sofa.util import f\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_f(self):\n        self.assertEqual(f(), 1)\n", encoding="utf-8")
            for args in (["init", "-q", str(tree)],
                         ["-C", str(tree), "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"],
                         ["-C", str(tree), "-c", "user.email=t@t", "-c", "user.name=t",
                          "commit", "-q", "-m", "init"]):
                subprocess.run(["git", *args], check=True, capture_output=True)
            head = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], check=True,
                                  capture_output=True, text=True).stdout.strip()
            w = worker()
            self.assertEqual(w.test_inventory_revision(tree), head)
            inventory = w.test_inventory(tree)
            self.assertIsInstance(inventory, list)
            self.assertIn("tests.test_sample.SampleTests.test_f", inventory)
            self.assertFalse([i for i in inventory if "FailedTest" in i])
            (base / "plain").mkdir()
            self.assertEqual(w.test_inventory_revision(base / "plain"), "")


class CancelTests(unittest.TestCase):
    def test_cancel_swallows_the_ledger_pause_and_keeps_the_original_failure(self):
        # When the request was sent but unreconciled the ledger pauses and raises; that must not replace the
        # step's real failure (a timeout classifies transient, the pause wording classified fatal).
        class Ledger:
            def __init__(self):
                self.cancelled = []

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                self.cancelled.append((run, reason))
                raise Refused("unreconciled provider request; reservation retained")

        led = Ledger()
        w = Worker(".", ".", FakeStore(), led, OP, {}, {}, {}, "stamp", "x", None)
        w.log = lambda *a, **k: None
        w._cancel("run-1", "TimeoutError: timed out")   # must not raise
        self.assertEqual(led.cancelled, [("run-1", "TimeoutError: timed out")])

    def test_cancel_does_not_touch_a_run_that_is_not_reserved(self):
        class Ledger:
            def __init__(self):
                self.cancelled = []

            def get(self, run):
                return {"state": "done"}

            def cancel(self, run, reason):
                self.cancelled.append(run)

        led = Ledger()
        w = Worker(".", ".", FakeStore(), led, OP, {}, {}, {}, "stamp", "x", None)
        w._cancel("run-1", "x")
        self.assertEqual(led.cancelled, [])


class ProveGuardsTests(unittest.TestCase):
    def test_a_pending_guard_is_proved_when_its_mutation_still_applies(self):
        # A guard that was red before implementation declares its mutation against code implement rewrote. A
        # stale old is rejected before any worktree and reaches the caller's rejected list instead of the
        # proofs; a mutation that still applies is proven and keeps its record in the proofs.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        proved = []

        def fake(tree, g, unit):
            proved.append(g["case"])
            if g["case"].endswith("test_stale"):
                return {"case": g["case"], "proof": "rejected", "reason": "stale-old",
                        "path": "src/sofa/implement.py", "head_excerpt": "1: def prove_guard"}
            return {"case": g["case"], "proof": "pass",
                    "detail": "the guard case failed under the mutation"}
        w.prove_guard = fake
        rejected = []
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_stale"},
                                 {"case": "tests.t.Guard.test_applies"},
                                 {"case": "tests.t.Guard.test_green"}],
                      "pending_guard_cases": ["test_stale", "test_applies"]}}
        out = w.prove_guards(".", m, rejected)
        # every guard is attempted, including the pending ones; the rejected stale old reaches the caller's
        # rejected list, the rest keep their record in the proofs.
        self.assertEqual(proved, ["tests.t.Guard.test_stale", "tests.t.Guard.test_applies",
                                  "tests.t.Guard.test_green"])
        self.assertEqual([p["case"] for p in out],
                         ["tests.t.Guard.test_applies", "tests.t.Guard.test_green"])
        self.assertEqual([r["case"] for r in rejected], ["tests.t.Guard.test_stale"])
        self.assertEqual(rejected[0]["reason"], "stale-old")

    def test_stale_mutation_without_implementation_diff_is_rejected_without_worktree(self):
        # With no protection diff to fall back to, a stale preimage still reaches the caller's rejected list
        # without creating a worktree; this is a proof refusal, not a declare-time correction loop.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "src" / "sofa").mkdir(parents=True)
        (tree / "src" / "sofa" / "implement.py").write_text(
            "def prove_guard(self, tree, guard, unit): return 1", encoding="utf-8")
        # The hint must come from the mutation's own path, not another file in the tree.
        (tree / "src" / "implement.py").write_text("def prove_guard(self, tree, guard, unit):\n    return 1\n",
                                                   encoding="utf-8")
        touched = []
        w.git = lambda *a, **k: touched.append(a) or "0" * 40
        guard = {"criterion": "C1", "case": "tests.t.Guard.test_stale",
                 "mutation": {"path": "src/sofa/implement.py", "old": "STALE OLD PREIMAGE", "new": "x"}}
        rejected = []
        out = w.prove_guards(tree, {"impl": {"guards": [guard]}}, rejected)
        self.assertEqual(touched, [])                       # no worktree add, no check run
        self.assertEqual([p["case"] for p in out], [])      # absent from the returned proofs list
        self.assertEqual([r["case"] for r in rejected], ["tests.t.Guard.test_stale"])
        record = rejected[0]
        self.assertEqual(record["proof"], "rejected")
        self.assertEqual(record["reason"], "stale-old")
        self.assertEqual(record["criterion"], "C1")
        self.assertEqual(record["path"], "src/sofa/implement.py")
        self.assertTrue(record["head_excerpt"].startswith("1: "))
        self.assertIn("def prove_guard", record["head_excerpt"])

    def test_prove_guard_without_diff_or_mutation_names_wrong_change_repair(self):
        # C5: with no boundary diff and no mutation, the refusal must still name the
        # repair input: declare wrong_change for the criterion; the mutation fallback
        # wording is gone.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        guard = {"criterion": "C5", "case": "tests.t.Guard.test_probe"}
        proof = w.prove_guard(".", guard, w.p["project_checks"]["sofa"]["commands"])
        self.assertEqual(proof["proof"], "fail")
        self.assertIn("declare wrong_change for the criterion", proof["detail"])
        self.assertIn("differential proof needs an implementation diff to revert",
                      proof["detail"])
        self.assertNotIn("{path,old,new} mutation fallback", proof["detail"])

    def test_a_stale_guard_stays_visible_on_the_production_two_arg_call(self):
        # advance() calls prove_guards(tree, m) with no list. A rejected record must not vanish there: the
        # verifier and the protection path would lose the only signal that implement rewrote a guard's preimage.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.prove_guard = lambda tree, g, unit: {"case": g["case"], "proof": "rejected", "reason": "stale-old",
                                               "path": "src/sofa/implement.py", "head_excerpt": "1: def x"}
        out = w.prove_guards(".", {"impl": {"guards": [{"case": "tests.t.Guard.test_stale"}]}})
        self.assertEqual([p["case"] for p in out], ["tests.t.Guard.test_stale"])
        self.assertEqual(out[0]["reason"], "stale-old")

    def test_an_unappliable_pending_guard_is_surfaced_not_dropped(self):
        # A pending guard whose preimage is present but whose apply failed ambiguously takes the same route as
        # an outright stale preimage: the caller's list receives the record, with its own reason.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.prove_guard = lambda tree, g, unit: {"case": g["case"], "proof": "fail",
                                               "detail": "the declared mutation did not apply: ambiguous"}
        rejected = []
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_pending"}],
                      "pending_guard_cases": ["test_pending"]}}
        self.assertEqual(w.prove_guards(".", m, rejected), [])
        self.assertEqual([r["case"] for r in rejected], ["tests.t.Guard.test_pending"])
        self.assertEqual(rejected[0]["proof"], "rejected")
        self.assertEqual(rejected[0]["reason"], "did-not-apply")


class GuardProofsCompositionTests(unittest.TestCase):
    """The guard-proofs chain: real prove_guards output is stored by advance at check-build and
    handed to the review turn in the same list, same order, skipped entry included."""

    def _worker(self):
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        return w

    def _git_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(tree)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tree), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "--allow-empty", "-qm", "base"], check=True, capture_output=True)
        return tree

    def test_advance_records_the_real_prove_guards_output_at_check_build(self):
        # C3: advance at check-build runs the real prove_guards, records its output in
        # impl["guard_proofs"] verbatim and moves to verify-done without a protection correction.
        store = FakeStore()
        w = self._worker()
        w.store = store
        w.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        w.prove_guard = lambda tree, g, unit: {"case": g["case"], "proof": "pass",
                                               "detail": "the guard case failed under the mutation"}
        t = task("check-build", ["sofa:q-ready-for-implementation", "sofa:next-check-build"])
        m = t["metadata"]["sofa"]
        m["impl"] = {"tree": str(self._git_tree()),
                     "guards": [{"case": "tests.t.Guard.test_pending",
                                 "mutation": {"path": "src/sofa/implement.py", "old": "a", "new": "b"}}],
                     "pending_guard_cases": ["test_pending"]}
        self.assertEqual(w.advance(t), "verify-done")
        self.assertEqual(m["impl"]["guard_proofs"], [
            {"case": "tests.t.Guard.test_pending", "proof": "pass",
             "detail": "the guard case failed under the mutation"}])
        self.assertIsNone(m["impl"].get("last_correction"))          # a clean pass schedules no rework
        self.assertIn("sofa:next-verify-done", store.calls[0]["add"])
        self.assertNotIn("sofa:next-protect-tests", store.calls[0]["add"])
        # The other half of the filter: a proof that needs protection routes back to the protection step,
        # never forward to verify-done. A case that only ever sees a passing proof stays green when
        # src/sofa/implement.py:1046-1048 stops consulting the proofs, so drive the protective branch too.
        held = FakeStore()
        w2 = self._worker()
        w2.store = held
        w2.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        w2.prove_guard = lambda tree, g, unit: {"case": g["case"], "proof": "weak",
                                                "detail": "the suite failed, but not on the guard's own case"}
        t2 = task("check-build", ["sofa:q-ready-for-implementation", "sofa:next-check-build"])
        m2 = t2["metadata"]["sofa"]
        m2["impl"] = {"tree": str(self._git_tree()),
                      "guards": [{"case": "tests.t.Guard.test_pending",
                                  "mutation": {"path": "src/sofa/implement.py", "old": "a", "new": "b"}}]}
        self.assertEqual(w2.advance(t2), "protect-tests")
        self.assertEqual(m2["impl"]["guard_proofs"], [
            {"case": "tests.t.Guard.test_pending", "proof": "weak",
             "detail": "the suite failed, but not on the guard's own case"}])
        self.assertEqual(m2["next_step"], "protect-tests")
        self.assertIn("sofa:next-protect-tests", held.calls[0]["add"])
        self.assertNotIn("sofa:next-verify-done", held.calls[0]["add"])

    def test_review_context_carries_the_advance_guard_proofs_in_order(self):
        # C2: the review turn must see the guard proofs advance recorded - the exact same list,
        # same order, with a skipped pending-guard entry present when one was produced.
        from sofa.promote import Promoter
        w = Promoter(".", ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        w.git = lambda *a, **k: "b" * 40
        t = task("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        # Promoter.review reads the item's title and description into the review context; the shared task()
        # fixture carries neither, so the review turn would raise KeyError: 'title' before any turn ran.
        t.update(title="Guard proofs compose into review",
                 description="the review reads the proofs advance recorded")
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low", "severity": "minor"}
        with tempfile.TemporaryDirectory() as tmp:
            m["impl"] = {"tree": tmp, "base": "a" * 40,
                         "guard_proofs": [
                             {"case": "tests.t.Guard.test_gone", "proof": "rejected",
                              "reason": "did-not-apply", "path": "src/sofa/implement.py",
                              "detail": "the declared mutation did not apply"},
                             {"case": "tests.t.Guard.test_held", "proof": "pass",
                              "detail": "the guard case failed under the mutation"}]}
            captured = []

            def fake_model_turn(task_, step, context, *, process=None, perspective=None):
                captured.append(context)
                return {"verdict": "LGTM", "findings": [], "evidence": "none",
                        "change_risk": "low"}, "run-1"

            w.model_turn = fake_model_turn
            w.finalize = lambda run, out: None
            self.assertEqual(w.review(t, m), "merge")       # accept path: no gate, no rework
        recorded = m["impl"]["guard_proofs"]
        self.assertEqual(m["next_step"], "merge")           # accepted without rework or a gate
        self.assertEqual(len(captured), 2)                  # one turn per selected perspective
        for context in captured:
            self.assertIs(context["guard_proofs"], recorded)
            self.assertEqual(context["guard_proofs"], recorded)
        self.assertEqual([p["case"] for p in recorded],
                         ["tests.t.Guard.test_gone", "tests.t.Guard.test_held"])
        self.assertEqual(recorded[0]["reason"], "did-not-apply")   # the skipped entry survives

    def test_new_class_and_guard_helpers_stay_lint_and_type_clean(self):
        # C5: the composition surface stays inside the pinned tool gates; the repository-wide
        # lint and type checks are the runner's commands, so this case only pins their witnesses.
        from sofa.implement import Worker as W  # imported cleanly: no F401 in this module
        import sofa.promote as promote_module
        self.assertTrue(hasattr(W, "prove_guards"))
        self.assertTrue(hasattr(promote_module.Promoter, "review"))
        # The proof filter is part of this surface. Pin both sides of it, so a mutation of
        # src/sofa/implement.py:980 fails here rather than only in some neighbouring case.
        self.assertTrue(W.proof_needs_protection({"case": "tests.t.Guard.test_a", "proof": "weak"}))
        self.assertFalse(W.proof_needs_protection({"case": "tests.t.Guard.test_a", "proof": "pass"}))
        self.assertFalse(W.proof_needs_protection(
            {"case": "tests.t.Guard.test_a", "proof": "rejected", "reason": "did-not-apply"}))
        # And drive the check-build filter itself, so a mutation that stops it consulting the proofs is a
        # failure of this case, not a green run with a wrong route.
        held = FakeStore()
        w = self._worker()
        w.store = held
        w.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        w.prove_guard = lambda tree, g, unit: {"case": g["case"], "proof": "weak",
                                               "detail": "the suite failed, but not on the guard's own case"}
        t = task("check-build", ["sofa:q-ready-for-implementation", "sofa:next-check-build"])
        m = t["metadata"]["sofa"]
        m["impl"] = {"tree": str(self._git_tree()),
                     "guards": [{"case": "tests.t.Guard.test_probe",
                                 "mutation": {"path": "src/sofa/implement.py", "old": "a", "new": "b"}}]}
        self.assertEqual(w.advance(t), "protect-tests")
        self.assertEqual(m["impl"]["guard_proofs"], [
            {"case": "tests.t.Guard.test_probe", "proof": "weak",
             "detail": "the suite failed, but not on the guard's own case"}])
        self.assertIn("sofa:next-protect-tests", held.calls[0]["add"])


class MutationOccursTests(unittest.TestCase):
    """C3: mutation_occurs reads tree/path text; True only for the exact old substring."""

    def _tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def test_mutation_occurs_true_at_head(self):
        from sofa.implement import mutation_occurs
        tree = self._tree()
        (tree / "src" / "sofa").mkdir(parents=True)
        (tree / "src" / "sofa" / "implement.py").write_text("def prove_guard():\n    return 1\n",
                                                            encoding="utf-8")
        self.assertTrue(mutation_occurs(tree, "src/sofa/implement.py", "    return 1\n"))

    def test_mutation_occurs_false_when_absent(self):
        from sofa.implement import mutation_occurs
        tree = self._tree()
        (tree / "src").mkdir()
        (tree / "src" / "implement.py").write_text("a = 1\n", encoding="utf-8")
        self.assertFalse(mutation_occurs(tree, "src/implement.py", "return 2"))

    def test_mutation_occurs_false_for_symlink(self):
        from sofa.implement import mutation_occurs
        tree = self._tree()
        (tree / "src").mkdir()
        (tree / "real.py").write_text("target = 1\n", encoding="utf-8")
        (tree / "src" / "link.py").symlink_to(tree / "real.py")
        # The link's target holds the old, so following the link would answer True.
        self.assertFalse(mutation_occurs(tree, "src/link.py", "target = 1"))

    def test_mutation_occurs_false_for_missing_file(self):
        from sofa.implement import mutation_occurs
        self.assertFalse(mutation_occurs(self._tree(), "src/absent.py", "x"))


class InventoryStampSitesTests(unittest.TestCase):
    """C6: every site that stores the test inventory also stores the revision stamp
    from the same tree, and the verify-done context passes the stored stamp beside
    the ids. Grep-level pairing over src/sofa/implement.py, as the criterion allows."""

    def test_every_collection_site_sets_the_stamp_from_the_same_tree(self):
        import sofa.implement
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        lines = source.splitlines()
        sites = [i for i, line in enumerate(lines)
                 if 'test_inventory"] = self.test_inventory(tree)' in line]
        self.assertGreaterEqual(len(sites), 3,
                                "expected the protect, check-build and apply_model_step collection sites")
        for i in sites:
            window = "\n".join(lines[i:i + 3])
            self.assertIn('test_inventory_revision"] = self.test_inventory_revision(tree)', window,
                          "line %d stores the inventory without the revision stamp from the same tree"
                          % (i + 1))
        # Existence first: a pairing check that runs only when the line is found passes vacuously when a
        # later edit deletes the pass-through, so the guard would stop sensing the behavior it claims.
        passes = [i for i, line in enumerate(lines)
                  if 'ctx["test_inventory"] = impl.get("test_inventory", [])' in line]
        self.assertEqual(len(passes), 1,
                         "expected exactly one verify-done pass-through of the stored inventory")
        for i in passes:
            window = "\n".join(lines[i:i + 2])
            self.assertIn('ctx["test_inventory_revision"] = impl.get("test_inventory_revision", "")',
                          window, "line %d passes no stored stamp to the verify-done context" % (i + 1))


class WorktreeRelinkTests(unittest.TestCase):
    """A host-side `git worktree prune` reaches this repo's `.git` from another namespace (the repo is
    bind-mounted into the container) and cannot resolve the container-local task-worktree paths, so it removes
    every admin dir while leaving the directories. Sofa must detect and re-link, never use a broken tree."""

    def _g(self, *args, cwd):
        subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)

    def _repo_with_worktree(self, tmp):
        repo, state = Path(tmp) / "repo", Path(tmp) / "state"
        repo.mkdir()
        self._g("init", "-q", "-b", "main", cwd=repo)
        (repo / "f.txt").write_text("hi\n", encoding="utf-8")
        self._g("add", "-A", cwd=repo)
        self._g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init", cwd=repo)
        tree = state / "work" / "sofa-1"
        self._g("worktree", "add", "-q", "-b", "sofa/task-sofa-1", str(tree), cwd=repo)
        return repo, state, tree

    def test_a_pruned_admin_dir_is_detected_and_relinked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, state, tree = self._repo_with_worktree(tmp)
            w = worker()
            w.repo, w.state = repo, state
            task = {"id": "sofa-1", "metadata": {"sofa": {}}}
            m = task["metadata"]["sofa"]
            m["impl"] = {"tree": str(tree)}
            self.assertTrue(w.worktree_ok(tree))
            # Simulate the external prune: the admin dir vanishes, the directory and its `.git` link remain.
            admin = repo / ".git" / "worktrees" / "sofa-1"
            self.assertTrue(admin.is_dir())
            shutil.rmtree(admin)
            self.assertFalse(w.worktree_ok(tree))
            self.assertFalse(w.tree_exists(m))
            w.ensure_worktree(task, m)
            self.assertTrue(w.worktree_ok(tree))
            self.assertTrue(w.tree_exists(m))
            # An uncommitted edit survives the re-link and still shows as a modification.
            (tree / "f.txt").write_text("changed\n", encoding="utf-8")
            self.assertIn("f.txt", w.git(tree, "status", "--porcelain"))

    def test_prove_guards_resumes_after_carried_proof(self):
        # An interrupted pass keeps every proof put before it: the retry skips the already carried
        # case and re-proves at most the guard that was in flight (loss <= one guard).
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.git = lambda tree, *args: "c" * 40   # same head across the interrupted pass and its retry
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two", "tests.t.Guard.test_three"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            if g["case"].endswith("test_two") and len(calls) == 2:
                raise InterruptedError("operator interruption mid-pass")
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        with self.assertRaises(InterruptedError):
            w.prove_guards(".", m)
        self.assertEqual(calls, ["tests.t.Guard.test_one", "tests.t.Guard.test_two"])
        out = w.prove_guards(".", m)
        # the carried proof for test_one is reused, not re-proved; test_two and test_three are proved
        self.assertEqual(calls, ["tests.t.Guard.test_one", "tests.t.Guard.test_two",
                                 "tests.t.Guard.test_two", "tests.t.Guard.test_three"])
        self.assertEqual([p["case"] for p in out], cases)
        self.assertEqual(calls.count("tests.t.Guard.test_two"), 2)   # loss bounded by one guard

    def test_guard_proofs_keyed_by_head(self):
        # The proof carry is keyed by the tree HEAD: same head carries the proofs, a new head
        # discards them so every guard is proved again against the code it must fail.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        head = {"value": "a" * 40}
        w.git = lambda tree, *args: head["value"]
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two", "tests.t.Guard.test_three"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        w.prove_guards(".", m)                    # head a: proves all three
        self.assertEqual(calls, cases)
        w.prove_guards(".", m)                    # same head: proofs carried, nothing re-proved
        self.assertEqual(calls, cases)
        head["value"] = "b" * 40
        moved = w.prove_guards(".", m)            # new HEAD discards the carried proofs
        self.assertEqual(calls, cases + cases)    # every guard re-proved
        self.assertEqual([p["case"] for p in moved], cases)
        m["impl"]["guards"][0]["mutation"] = {"path": "p.py", "old": "a", "new": "b"}
        w.prove_guards(".", m)              # a re-declared guard at the same head re-proves every guard
        self.assertEqual(calls, cases + cases + cases)

    def test_a_failed_proof_is_not_carried_so_the_next_pass_re_proves_it(self):
        # Only a pass may be replayed: a fail proof is not evidence for the current inputs, so a transient
        # failure (a timeout under the mutation run) is re-proved on the retry instead of being latched.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.git = lambda tree, *args: "c" * 40
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls, state = [], {"test_two": "fail"}

        def fake(tree, g, unit):
            calls.append(g["case"])
            verdict = state.get(g["case"].split(".")[-1], "pass")
            return {"case": g["case"], "proof": verdict, "detail": "the guard stayed green under the mutation"}
        w.prove_guard = fake
        self.assertEqual([p["proof"] for p in w.prove_guards(".", m)], ["pass", "fail"])
        state["test_two"] = "pass"                 # the test is repaired, or the transient goes away
        out = w.prove_guards(".", m)               # same head: only the failed guard is proved again
        self.assertEqual(calls, cases + ["tests.t.Guard.test_two"])
        self.assertEqual([p["proof"] for p in out], ["pass", "pass"])

    def test_a_re_declared_mutation_or_command_at_the_same_head_discards_the_carry(self):
        # The key covers what the proof was made against, not only the tree HEAD: a re-declared mutation or a
        # changed check command re-proves every guard instead of replaying a proof of other inputs.
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.git = lambda tree, *args: "c" * 40
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_one",
                                  "mutation": {"path": "p.py", "old": "a", "new": "b"}}]}}
        calls = []

        def fake(tree, g, unit):
            calls.append((g["case"], (g.get("mutation") or {}).get("old")))
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        w.prove_guards(".", m)
        w.prove_guards(".", m)                     # unchanged declaration and head: carried, nothing re-proved
        self.assertEqual([c[1] for c in calls], ["a"])
        m["impl"]["guards"][0]["mutation"] = {"path": "p.py", "old": "a2", "new": "b"}
        out = w.prove_guards(".", m)               # the proof of the old mutation proves nothing here
        self.assertEqual([c[1] for c in calls], ["a", "a2"])
        self.assertEqual([p["case"] for p in out], ["tests.t.Guard.test_one"])
        w.p["project_checks"]["sofa"]["commands"] = [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "y"}]
        w.prove_guards(".", m)                     # a changed check command re-proves too
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1], ("tests.t.Guard.test_one", "a2"))


class QuarantineTests(unittest.TestCase):
    """A worktree whose git link itself is gone cannot be re-linked: ensure_worktree must quarantine it
    (renamed aside, never deleted, so untracked work survives for inspection) and recreate the task tree,
    instead of refusing and leaving the task permanently unclaimable."""

    def _g(self, *args, cwd):
        subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)

    def _repo_with_worktree(self, tmp):
        repo, state = Path(tmp) / "repo", Path(tmp) / "state"
        repo.mkdir()
        self._g("init", "-q", "-b", "main", cwd=repo)
        (repo / "f.txt").write_text("hi\n", encoding="utf-8")
        self._g("add", "-A", cwd=repo)
        self._g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init", cwd=repo)
        tree = state / "work" / "sofa-1"
        self._g("worktree", "add", "-q", "-b", "sofa/task-sofa-1", str(tree), cwd=repo)
        return repo, state, tree

    def test_an_untracked_file_survives_a_quarantined_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, state, tree = self._repo_with_worktree(tmp)
            w = worker()
            w.repo, w.state = repo, state
            task = {"id": "sofa-1", "metadata": {"sofa": {}}}
            m = task["metadata"]["sofa"]
            m["impl"] = {"tree": str(tree)}
            (tree / "keep.txt").write_text("precious\n", encoding="utf-8")
            (tree / ".git").unlink()          # the link itself is gone: relink is impossible
            self.assertFalse(w.worktree_ok(tree))
            events = []
            w.log = lambda event, **fields: events.append((event, fields))
            w.ensure_worktree(task, m)         # must quarantine, not raise and not delete
            self.assertTrue(w.worktree_ok(tree))       # the task tree was rebuilt and is usable
            self.assertEqual(w.tree_of(m), tree)
            quarantined = state / "work" / "sofa-1.broken-stamp"
            self.assertTrue(quarantined.is_dir())       # moved aside, never deleted
            self.assertEqual((quarantined / "keep.txt").read_text(encoding="utf-8"), "precious\n")
            # The recovery is recorded with the issue, the quarantine path and the reason: the rename alone is
            # the operator's only trace of a lost worktree, so a silent recovery is not a recovery.
            self.assertEqual([event for event, _ in events], ["implement.worktree_quarantined"])
            fields = events[0][1]
            self.assertEqual(fields["issue"], "sofa-1")
            self.assertEqual(fields["path"], str(quarantined))
            self.assertIn("no git link", fields["reason"])

    def test_a_broken_worktree_is_made_usable_without_a_second_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, state, tree = self._repo_with_worktree(tmp)
            w = worker()
            w.repo, w.state = repo, state
            task = {"id": "sofa-1", "metadata": {"sofa": {}}}
            m = task["metadata"]["sofa"]
            (tree / ".git").unlink()          # the link itself is gone: relink is impossible
            w.ensure_worktree(task, m)
            self.assertTrue(w.worktree_ok(tree))
            w.ensure_worktree(task, m)         # a second pass must not refuse the now-usable tree
            self.assertTrue(w.worktree_ok(tree))
            self.assertEqual(w.tree_of(m), tree)
            self.assertEqual(w.git(tree, "rev-parse", "--abbrev-ref", "HEAD"), "sofa/task-sofa-1")
            broken = sorted(p.name for p in (state / "work").iterdir() if ".broken-" in p.name)
            self.assertEqual(broken, ["sofa-1.broken-stamp"])   # one quarantine, never a second


class StepTests(unittest.TestCase):
    def test_verdict_of_folds_model_spellings(self):
        self.assertEqual(verdict_of("protected"), "protected")
        self.assertEqual(verdict_of("Protected_After_Additions"), "protected-after-additions")
        self.assertEqual(verdict_of("protected with additions"), "protected-after-additions")
        self.assertEqual(verdict_of("unprotected-with-reasons"), "unprotected-with-reasons")
        self.assertEqual(verdict_of("unprotected, missing tests"), "unprotected-with-reasons")
        self.assertEqual(verdict_of("something else"), "something-else")   # normalized, then rejected as unknown

    def test_order_is_one_linear_sequence(self):
        self.assertEqual(next_step("worktree"), "related-tasks")
        self.assertEqual(next_step("protect-tests"), "implement")
        self.assertEqual(next_step("verify-quality"), "review-prepare")
        self.assertEqual(ORDER[-1], "review-prepare")

    def test_route_uses_the_verifier_for_verification_steps(self):
        w = worker()
        self.assertEqual(w.route("implement")["model"], OP["model"])
        self.assertEqual(w.route("protect-tests")["model"], OP["verifier_model"])
        self.assertEqual(w.route("verify-done")["model"], OP["verifier_model"])
        self.assertEqual(w.route("verify-quality")["model"], OP["verifier_model"])
        self.assertEqual(w.route("verify-done")["input_usd_per_token"], OP["verifier_input_usd_per_token"])

    def test_the_verifier_route_defaults_to_more_output_head_room_than_the_implementer(self):
        # A reasoning verifier spends most of its completion budget before the answer, so the default verifier
        # cap must exceed the implementer's or a long deliberation truncates the JSON the step returns.
        w = worker()
        self.assertEqual(w.route("implement")["max_output_tokens"], OP["output"])
        self.assertGreater(w.route("protect-tests")["max_output_tokens"], OP["output"])
        # merge-conflict emits long exact-edit JSON after reasoning too, and stays on the implementer model.
        self.assertGreater(w.route("merge-conflict")["max_output_tokens"], OP["output"])
        self.assertEqual(w.route("merge-conflict")["model"], OP["model"])

    def test_an_explicit_verifier_output_wins_over_the_default(self):
        w = worker()
        w.op = dict(OP, verifier_output=200000)
        self.assertEqual(w.route("verify-done")["max_output_tokens"], 200000)

    def test_route_requires_a_distinct_verifier(self):
        w = worker()
        w.op = dict(OP, verifier_model=OP["model"])
        with self.assertRaises(Refused):
            w.route("verify-done")

    def test_a_missing_or_none_worktree_is_a_clear_refusal(self):
        w = worker()
        self.assertFalse(w.tree_exists({"impl": {"tree": None}}))   # a park/merge set it to None
        self.assertFalse(w.tree_exists({}))
        with self.assertRaises(Refused):
            w.tree_of({"impl": {"tree": None}})

    def test_normalize_touchpoint_strips_line_ranges_and_trailing_slashes(self):
        w = worker()
        self.assertEqual(w.normalize_touchpoint("sofa/controller.py:34,249-262"), "sofa/controller.py")
        self.assertEqual(w.normalize_touchpoint("tests/"), "tests")
        self.assertEqual(w.normalize_touchpoint("./sofa/x.py (new)"), "sofa/x.py")

    def test_normalize_touchpoint_keeps_spaces_in_the_path(self):
        w = worker()
        self.assertEqual(w.normalize_touchpoint("Project Configuration/process.sofa.yaml:26-32"),
                         "Project Configuration/process.sofa.yaml")
        self.assertEqual(w.normalize_touchpoint("Project Configuration/process.sofa.yaml"),
                         "Project Configuration/process.sofa.yaml")

    def test_normalize_touchpoint_strips_a_symbol_suffix(self):
        w = worker()
        self.assertEqual(w.normalize_touchpoint("sofa/ledger.py:cancel"), "sofa/ledger.py")
        self.assertEqual(w.normalize_touchpoint("sofa/intake.py::main"), "sofa/intake.py")
        self.assertEqual(w.normalize_touchpoint("sofa/planning.py:86-105 shortlist()"), "sofa/planning.py")
        self.assertEqual(w.normalize_touchpoint("tests/test_profile.py:44-51 (read-only, protected)"),
                         "tests/test_profile.py")
        self.assertEqual(w.normalize_touchpoint("tests/ (26 files, read-only)"), "tests")

    def test_known_case_accepts_the_forms_a_model_uses(self):
        inventory = ["tests.test_preflight.ConfigTests.test_inside_chufu_raises_when_dockerenv_file_is_missing"]
        w = worker()
        for form in ("test_inside_chufu_raises_when_dockerenv_file_is_missing",
                     "ConfigTests.test_inside_chufu_raises_when_dockerenv_file_is_missing",
                     "tests.test_preflight.ConfigTests.test_inside_chufu_raises_when_dockerenv_file_is_missing"):
            with self.subTest(form=form):
                self.assertTrue(w.known_case(form, inventory))
        self.assertFalse(w.known_case("ConfigTests.test_inside_chufu_raises_without_dockerenv_file",
                                      inventory))   # an invented name must not pass
        self.assertFalse(w.known_case("", inventory))

    def test_pending_guard_tolerates_a_module_that_does_not_collect_yet(self):
        # A TDD guard for a module the change creates imports production code that is not there yet; its module
        # reports a _FailedTest placeholder, so its cases cannot be in the inventory and must not be refused.
        inventory = ["unittest.loader._FailedTest.tests.sofa.test_dashboard",
                     "tests.sofa.test_storage.ShapeTests.test_records"]
        w = worker()
        self.assertTrue(w.pending_guard({"path": "tests/sofa/test_dashboard.py"}, inventory))
        self.assertTrue(w.pending_guard({"path": "src/sofa/dashboard.py",
                                         "case": "tests.sofa.test_dashboard.BacklogTests.test_x"}, inventory))
        self.assertFalse(w.pending_guard({"path": "tests/sofa/test_other.py"}, inventory))
        self.assertFalse(w.pending_guard({"path": ""}, inventory))
        self.assertFalse(w.pending_guard({"path": "tests/sofa/test_dashboard.py"}, []))
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests" / "sofa").mkdir(parents=True)
            (tree / "tests" / "sofa" / "test_cond.py").write_text(
                "class ReuseCase:\n    def test_reuse(self):\n        pass\n\n"
                "if _READY:\n    class CountDriftCase:\n        def test_quoted_count(self):\n            pass\n",
                encoding="utf-8")
            partial = ["tests.sofa.test_cond.ReuseCase.test_reuse"]
            self.assertTrue(w.pending_guard(
                {"path": "tests/sofa/test_cond.py",
                 "case": "tests.sofa.test_cond.CountDriftCase.test_quoted_count"}, partial, tree))
            self.assertFalse(w.pending_guard(
                {"path": "tests/sofa/test_cond.py",
                 "case": "tests.sofa.test_cond.CountDriftCase.test_typo"}, partial, tree))

    def test_a_protection_correction_returns_to_the_protection_step(self):
        w = worker()
        m = {"assessment": {"change_risk": "low"}, "impl": {}}
        self.assertEqual(w.correct(task(), m, "the mutation is prose", nxt="protect-tests"), "protect-tests")
        self.assertEqual(w.correct(task(), m, "ordinary implement correction"), "implement")

    def test_guard_cases_fold_the_forms_the_model_writes(self):
        m = {"impl": {"guards": [
            {"case": "tests.test_preflight.ConfigTests.test_x"},
            {"case": "AccountingTests.test_a; AccountingTests.test_b"},
            {"case": "tests.test_scheduling_order.DeclaredPlanningOrderGuard"},
            {"criterion": "c9", "case": None}]}}
        self.assertEqual(guard_cases(m), {"test_x", "test_a", "test_b", "DeclaredPlanningOrderGuard"})

    def test_the_completion_budget_states_an_answer_reserve(self):
        self.assertIn("65536 tokens total", budget_note(65536))
        self.assertIn("16384 tokens for the final", budget_note(65536))
        self.assertIn("8192 tokens for the final", budget_note(32768))
        self.assertIn("2048 tokens for the final", budget_note(4096))

    def test_a_protection_verdict_is_normalized_to_the_edits(self):
        self.assertEqual(normalized_verdict("protected", [{"path": "x"}]), "protected-after-additions")
        self.assertEqual(normalized_verdict("protected-after-additions", []), "protected")
        self.assertEqual(normalized_verdict("protected", []), "protected")
        self.assertEqual(normalized_verdict("unprotected-with-reasons", []), "unprotected-with-reasons")

    def test_a_task_may_raise_but_not_lower_its_output_cap(self):
        route = {"max_output_tokens": 32768}
        self.assertEqual(output_cap(route, {"impl": {"max_output_tokens": 65536}}), 65536)
        self.assertEqual(output_cap(route, {"impl": {"max_output_tokens": 1000}}), 32768)
        self.assertEqual(output_cap(route, {"impl": {"max_output_tokens": 10 ** 9}}), 32768)
        self.assertEqual(output_cap(route, {}), 32768)

    def test_a_reproduction_must_be_collected_and_fail_on_its_own_case(self):
        green = {"passed": True, "checks": [{"name": "unit-tests", "passed": True, "failures": [],
                                             "counts": {"total": 201, "passed": 201}}]}
        red_on_new = {"passed": False, "checks": [{"name": "unit-tests", "passed": False,
                                                   "failures": ["test_the_defect"], "counts": None}]}
        red_elsewhere = {"passed": False, "checks": [{"name": "unit-tests", "passed": False,
                                                      "failures": ["test_unrelated"], "counts": None}]}
        lint = {"passed": False, "checks": [{"name": "lint", "passed": False, "failures": []}]}
        new = ["tests.test_x.Repro.test_the_defect"]
        # A pytest-style function is not collected, so the green suite proves nothing.
        self.assertEqual(reproduction_verdict([], green)[0], "uncollected")
        # A collected test that stays green is a pass, i.e. not reproduced.
        self.assertEqual(reproduction_verdict(new, green)[0], "green")
        # Red on the new case is the only trustworthy reproduction.
        self.assertEqual(reproduction_verdict(new, red_on_new)[0], "reproduced")
        # Red elsewhere (another case, or lint) is not a reproduction of this defect.
        self.assertEqual(reproduction_verdict(new, red_elsewhere)[0], "wrong-failure")
        self.assertEqual(reproduction_verdict(new, lint)[0], "wrong-failure")

    def test_a_failed_module_placeholder_still_proves_the_reproduction(self):
        # unittest reports a module that does not import in the exploration pass as a `_FailedTest` placeholder,
        # whose id carries the module but not the case, so an exact name match misses it. The baseline was green
        # and the edit added a test to tests/sofa/test_x.py, so a red suite is that test failing.
        report = {"passed": False, "checks": [{"name": "unit-tests", "passed": False,
                                               "failures": ["test_the_defect"], "counts": None}]}
        placeholder = ["unittest.loader._FailedTest.tests.sofa.test_x"]
        self.assertEqual(reproduction_verdict(placeholder, report, ["tests/sofa/test_x.py"])[0], "reproduced")
        # Without the edited path the failing case cannot be attributed to the new test.
        self.assertEqual(reproduction_verdict(placeholder, report)[0], "wrong-failure")

    def test_implement_refuses_edits_to_an_existing_file_outside_the_touchpoints(self):
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["touchpoints"] = ["sofa/profile.py", "tests/test_profile.py"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "sofa").mkdir()
            (tree / "sofa" / "runner.py").write_text("# existing\n", encoding="utf-8")
            out = {"edits": [{"path": "sofa/runner.py", "old": "old", "new": "new"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "implement")
        self.assertIn("outside the task's permitted files",
                      (m.get("impl") or {}).get("last_correction", ""))

    def test_an_implementer_edit_to_a_protected_guard_routes_to_protection(self):
        # A review finding that a guard is too weak cannot be resolved by the implementer (it may not edit a
        # protected test); route the rework to protect-tests instead of deadlocking on a test it cannot change.
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["touchpoints"] = ["docs/design/dashboard-design.md"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests").mkdir()
            (tree / "tests" / "test_guard.py").write_text("# existing guard\n", encoding="utf-8")
            out = {"edits": [{"path": "tests/test_guard.py", "old": "old", "new": "new"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "protect-tests")
        self.assertIn("protect-tests must extend them", (m.get("impl") or {}).get("last_correction", ""))

    def test_edit_scope_allows_a_declared_file_and_a_new_test_but_not_an_existing_outsider(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests").mkdir()
            (tree / "tests" / "test_runner.py").write_text("# existing\n", encoding="utf-8")
            allowed = {"sofa/profile.py"}
            self.assertTrue(edit_in_scope("sofa/profile.py", allowed, tree))
            self.assertTrue(edit_in_scope("tests/test_new.py", allowed, tree))        # a new sensor file
            self.assertFalse(edit_in_scope("tests/test_runner.py", allowed, tree))    # an existing outsider
            spaced = {"Project Configuration/process.sofa.yaml"}
            self.assertTrue(edit_in_scope("Project Configuration/process.sofa.yaml", spaced, tree))
            directory = {".sofa/memory", ".sofa/memory/conventions.md"}
            self.assertTrue(edit_in_scope(".sofa/memory/build-and-check-commands.md", directory, tree))
            self.assertFalse(edit_in_scope(".sofa/other.md", directory, tree))

    def test_related_tasks_may_only_name_offered_items(self):
        w, t = worker(), task("related-tasks")
        m = t["metadata"]["sofa"]
        m["impl"] = {"candidate_ids": ["sofa-2"]}
        self.assertEqual(w.apply_model_step(t, m, "related-tasks", {"related": ["sofa-2"]}, None), "protect-tests")
        with self.assertRaises(Refused):
            w.apply_model_step(t, m, "related-tasks", {"related": ["sofa-9"]}, None)

    def test_project_advances_and_switches_the_output_queue(self):
        store = FakeStore()
        w = worker(store)
        m = task()["metadata"]["sofa"]
        self.assertEqual(w.project(task(), m, "related-tasks"), "related-tasks")
        self.assertEqual(m["next_step"], "related-tasks")
        args = store.calls[-1]
        self.assertIn("sofa:next-related-tasks", args["add"])
        self.assertNotIn("sofa:q-pull-request", args["add"])
        out = task("review-prepare", ["sofa:q-" + QUEUE, "sofa:next-review-prepare"])
        self.assertEqual(w.project(out, out["metadata"]["sofa"], "pull-request"), "risk-audit")
        args = store.calls[-1]
        self.assertIn("sofa:q-pull-request", args["add"])
        self.assertIn("sofa:next-risk-audit", args["add"])
        self.assertTrue(args["remove"])

    def test_project_parks_on_a_failed_correction(self):
        w = worker()
        t = task()
        m = t["metadata"]["sofa"]
        self.assertEqual(w.project(t, m, None, parked=True), "parked")
        self.assertEqual(m["next_step"], "parked")

    def test_proof_failures_summarizes_only_failed_proofs(self):
        w = worker()
        text = w.proof_failures([
            {"criterion": "C1", "case": "X.y", "path": "a.py", "proof": "pass", "detail": "ok"},
            {"criterion": "C2", "case": "X.z", "path": "b.py", "proof": "weak", "detail": "not on its case"}])
        self.assertIn("C2", text)
        self.assertIn("not on its case", text)
        self.assertNotIn("C1", text)

    def test_a_stale_rejected_mutation_blocks_check_build_back_to_protection(self):
        w = worker()
        proofs = [
            {"criterion": "C1", "case": "X.y", "path": "a.py", "proof": "pass", "detail": "ok"},
            {"criterion": "C5", "case": "X.probe", "path": "src/a.py", "proof": "rejected",
             "reason": "stale-old"},
            {"criterion": "C6", "case": "X.pending", "path": "tests/t.py", "proof": "rejected",
             "reason": "did-not-apply"},
        ]
        self.assertTrue(w.proof_needs_protection(proofs[1]))
        self.assertFalse(w.proof_needs_protection(proofs[0]))
        self.assertFalse(w.proof_needs_protection(proofs[2]))
        text = w.proof_failures(proofs)
        self.assertIn("C5", text)
        self.assertIn("stale-old", text)
        self.assertNotIn("C1", text)

    def test_verification_failures_is_explicit_and_actionable(self):
        w = worker()
        out = {"integrity": "sensors-intact",
               "criteria": [{"id": "C1", "verdict": "pass", "evidence": "ok"},
                            {"id": "C4", "verdict": "fail", "evidence": "add the missing assertion"}]}
        text = w.verification_failures(out)
        self.assertIn("C4", text)
        self.assertIn("add the missing assertion", text)   # the fix is carried, not a fixed string
        self.assertNotIn("C1", text)                       # a passing criterion is not part of the rejection

    def test_only_an_unverifiable_criterion_opens_a_human_gate_not_a_rework(self):
        w = worker()
        only_unverifiable = {"integrity": "sensors-intact",
                             "criteria": [{"id": "C4", "verdict": "unverifiable", "evidence": "no shell"}]}
        self.assertTrue(w.verification_unverifiable(only_unverifiable))
        with_a_fail = {"integrity": "sensors-intact",
                       "criteria": [{"id": "C4", "verdict": "unverifiable", "evidence": "x"},
                                    {"id": "C5", "verdict": "fail", "evidence": "y"}]}
        self.assertFalse(w.verification_unverifiable(with_a_fail))   # a real failure reworks
        t = task("verify-done", ["sofa:q-ready-for-implementation", "sofa:next-verify-done"])
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "C4", "kind": "executable", "artifact": "tests/t.py",
                               "check": "c4", "expected": "ok"}]
        m["impl"] = {"implement_head": "a" * 40, "guard_proofs": [
            {"criterion": "C4", "case": "tests.t.Guard.test_c4", "proof": "pass", "detail": "ok"}]}
        w.test_integrity = lambda tree, boundary, head, declared=(): "sensors-intact"
        self.assertEqual(w.apply_model_step(t, m, "verify-done", only_unverifiable, None), "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "unverifiable_criteria")
        self.assertIsNone(w.apply_model_step(t, m, "verify-done", only_unverifiable, None))
        self.assertIn("process_review", m["impl"])
        self.assertNotIn("decision", m)
        self.assertIn("process review requested", m["park_reason"])

    def test_correction_limit_comes_from_the_risk_vocabulary(self):
        w = worker()
        low = w.risk["low"].get("verify_rounds_max", 2)
        self.assertEqual(w.correction_limit({"assessment": {"change_risk": "low"}}), low if isinstance(low, int) else 2)
        self.assertEqual(w.correction_limit({"assessment": {"change_risk": "unknown"}}), 2)


class ReviewBodyTests(unittest.TestCase):
    def test_review_body_is_human_readable(self):
        w = worker()
        t = {"id": "sofa-1", "title": "Right-align the cost column",
             "description": "The report's cost table must right-align numbers."}
        m = {"done_criteria": [{"id": "C1", "check": "run report", "expected": "aligned"}],
             "impl": {"related": ["sofa-2"],
                      "verification": {"integrity": "sensors-intact",
                                       "criteria": [{"id": "C1", "verdict": "pass", "evidence": "asserted"}],
                                       "handover": {"next": "check the header"}},
                      "prediction": {"probability": 0.8},
                      "last_check": {"checks": [{"name": "lint", "exit": 0}, {"name": "unit-tests", "exit": 0}]},
                      "review": {"stat": " a.py | 3 +"}}}
        body = w.review_body(t, m)
        self.assertIn("Right-align the cost column", body)
        self.assertIn("right-align numbers", body)
        self.assertIn("✅ PASS", body)
        self.assertIn("asserted", body)
        self.assertIn("Test integrity: acceptance tests left unchanged", body)
        self.assertNotIn("```json", body)          # no raw JSON blob for the reviewer
        self.assertIn("a.py | 3 +", body)

    def test_commit_subject_uses_the_work_class(self):
        w = worker()
        t = {"id": "sofa-1", "title": "Fix the report header"}
        self.assertEqual(w.commit_subject(t, {"assessment": {"work_class": "defect"}}), "fix: Fix the report header")
        self.assertEqual(w.commit_subject(t, {"assessment": {"work_class": "enhancement"}}),
                         "feat: Fix the report header")
        self.assertEqual(w.commit_subject(t, {"assessment": {}}, protect=True), "test: Fix the report header")


class DeliveryResultTests(unittest.TestCase):
    def test_delivery_reply_without_handover_is_normalized(self):
        out = result('{"related": ["sofa-2"], "evidence": "x"}',
                     {"step": "related-tasks", "delivery": True})
        self.assertEqual(out["related"], ["sofa-2"])
        self.assertEqual(out["handover"]["next"], "none")
        self.assertEqual(out["retrospective"]["cheaper"], "unsure")

    def test_planning_reply_normalizes_a_missing_handover(self):
        out = result('{"decision": "unique", "evidence": "x"}', {"step": "dedupe"})
        self.assertEqual(out["handover"]["next"], "none")
        self.assertEqual(out["retrospective"]["cheaper"], "unsure")


def reproduce_task():
    return {"id": "sofa-1", "labels": ["sofa:q-internal-defects", "sofa:next-reproduce"],
            "metadata": {"sofa": {"next_step": "reproduce", "done_criteria": []}}}


class ReproduceProjectionTests(unittest.TestCase):
    def project(self, nxt):
        store = FakeStore()
        task = reproduce_task()
        state = worker(store).project_reproduce(task, task["metadata"]["sofa"], nxt)
        return state, store.calls[0]

    def test_reproduced_hands_back_to_the_defect_graph(self):
        state, argv = self.project("internal-defects")
        self.assertEqual(state, "bisect-blame")
        self.assertIn("sofa:next-bisect-blame", argv["add"])
        self.assertIn("sofa:next-reproduce", argv["remove"])  # the reproduce cursor is removed

    def test_unreproduced_goes_to_the_unreproducible_queue(self):
        state, argv = self.project("unreproducible-defects")
        self.assertEqual(state, "diagnostic-coverage")
        self.assertIn("sofa:q-unreproducible-defects", argv["add"])
        self.assertIn("sofa:q-internal-defects", argv["remove"])  # the defect queue is left
        self.assertNotIn("sofa:next-bisect-blame", argv["add"])

    def test_a_park_frees_the_cursor(self):
        state, argv = self.project(None)
        self.assertEqual(state, "parked")
        self.assertIn("sofa:q-failed-work", argv["add"])


class ProtectFreshnessTests(unittest.TestCase):
    def test_fresh_only_without_prior_protection_or_implement_work(self):
        w = worker()
        self.assertTrue(w.protect_is_fresh({"base": "abc"}, "abc"))
        self.assertFalse(w.protect_is_fresh({"base": "abc"}, "def"))        # a protection commit moved HEAD
        self.assertFalse(w.protect_is_fresh({"base": "abc", "protection_head": "def"}, "abc"))
        self.assertFalse(w.protect_is_fresh({"base": "abc", "implement_head": "def"}, "abc"))
        self.assertFalse(w.protect_is_fresh({"base": None}, "abc"))


class IntegrityTests(unittest.TestCase):
    def test_only_new_test_files_is_intact(self):
        self.assertEqual(integrity_verdict(""), "sensors-intact")
        self.assertEqual(integrity_verdict("A\ttests/test_new.py"), "sensors-intact")
        self.assertEqual(integrity_verdict("M\ttests/test_a.py"), "sensors-touched")
        self.assertEqual(integrity_verdict("D\ttests/test_a.py"), "sensors-touched")
        self.assertEqual(integrity_verdict("R100\ttests/a.py\ttests/b.py"), "sensors-touched")
        self.assertEqual(integrity_verdict("A\ttests/x.py\nM\ttests/y.py"), "sensors-touched")
        # An edit to a file the task's own touchpoints declare is intended, not a weakened sensor.
        self.assertEqual(integrity_verdict("M\ttests/test_intake.py", {"tests/test_intake.py"}), "sensors-intact")
        self.assertEqual(integrity_verdict("M\ttests/test_intake.py", {"tests/other.py"}), "sensors-touched")

    def test_the_runner_diffs_the_implement_commit_against_the_protection_commit(self):
        import subprocess

        def run(*args):
            subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgSign=false",
                            "-C", str(tree), *args], check=True, capture_output=True)

        def capture(*args):
            return subprocess.run(["git", "-C", str(tree), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        def head():
            return capture("rev-parse", "HEAD")

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            run("init", "-q")
            (tree / "tests").mkdir()
            (tree / "tests" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
            (tree / "tests" / "test_b.py").write_text("b = 1\n", encoding="utf-8")
            run("add", "-A")
            run("commit", "-qm", "protect")
            protection = head()
            self.assertIsNone(worker().test_integrity(tree, None, protection))       # unknown boundary
            (tree / "tests" / "test_new.py").write_text("y = 2\n", encoding="utf-8")  # new file only
            run("add", "-A")
            run("commit", "-qm", "implement")
            implement = head()
            self.assertEqual(worker().test_integrity(tree, protection, implement), "sensors-intact")
            # The implement commit's own parent is an equivalent boundary when the protection head is unrecorded.
            self.assertEqual(worker().test_integrity(tree, implement + "^", implement), "sensors-intact")
            # A mid-flight merge of an upstream that edited its own test file is not the implementation's edit:
            # only the implementation's own commits are judged.
            branch = capture("rev-parse", "--abbrev-ref", "HEAD")
            run("checkout", "-q", "-b", "upstream", protection)   # diverge so the merge is a real merge commit
            (tree / "tests" / "test_b.py").write_text("b = 2\n", encoding="utf-8")
            run("add", "-A")
            run("commit", "-qm", "upstream edit")
            run("checkout", "-q", branch)
            run("merge", "--no-edit", "upstream")
            self.assertEqual(worker().test_integrity(tree, protection, head()), "sensors-intact")
            (tree / "tests" / "test_a.py").write_text("x = 3\n", encoding="utf-8")    # edit an existing sensor
            run("add", "-A")
            run("commit", "-qm", "rework")
            self.assertEqual(worker().test_integrity(tree, protection, head()), "sensors-touched")

    def test_a_stale_protection_head_falls_back_to_the_implement_parent(self):
        w = worker()
        w.log = lambda *args, **kwargs: None
        t = task()

        def fake_git(tree, *args):
            if args[:2] == ("merge-base", "--is-ancestor"):
                raise Refused("git merge-base exited 1: not an ancestor")
            raise AssertionError(args)

        w.git = fake_git
        self.assertEqual(w.integrity_boundary(t, ".", {"protection_head": "STALE"}, "HEAD"), "HEAD^")
        # A live protection commit remains the boundary when it is still in head's history.
        w.git = lambda tree, *args: None
        self.assertEqual(w.integrity_boundary(t, ".", {"protection_head": "PROTECT"}, "HEAD"), "PROTECT")

    def test_a_loader_placeholder_is_the_signal_a_pending_guard_needs(self):
        # A module the change will create cannot import yet, so its case is absent from the inventory and the
        # module shows as a _FailedTest placeholder. That placeholder is what pending_guard matches; dropping it
        # (as an over-eager "clean the inventory" pass once did) refuses every guard for a not-yet-written module.
        inventory = ["unittest.loader._FailedTest.tests.sofa.test_dashboard",
                     "tests.sofa.test_storage.ShapeTests.test_records"]
        w = worker()
        self.assertFalse(w.known_case("tests.sofa.test_dashboard.BacklogTests.test_x", inventory))
        self.assertTrue(w.pending_guard({"path": "tests/sofa/test_dashboard.py",
                                         "case": "tests.sofa.test_dashboard.BacklogTests.test_x"}, inventory))


class MutationHintTests(unittest.TestCase):
    def test_line_excerpt_numbers_and_preserves_indentation(self):
        content = "commands:\n      - name: lint\n        cmd: python -m ruff check .\n      - name: types\n"
        self.assertEqual(line_excerpt(content, "p.yaml:2-3"),
                         "2:       - name: lint\n3:         cmd: python -m ruff check .")
        self.assertEqual(line_excerpt(content, "p.yaml:2"), "2:       - name: lint")
        self.assertEqual(line_excerpt(content, "p.yaml").splitlines()[0], "1: commands:")
        self.assertEqual(len(line_excerpt(content, "p.yaml", limit=2).splitlines()), 2)

    def test_line_excerpt_clamps_a_range_past_the_file(self):
        content = "\n".join("l%d" % i for i in range(1, 31))
        self.assertEqual(line_excerpt(content, "p.yaml:99"), "30: l30")
        self.assertEqual(line_excerpt(content, "p.yaml:30-99"), "30: l30")

    def test_a_failed_preimage_echoes_the_declared_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "Project Configuration").mkdir()
            (tree / "Project Configuration" / "process.yaml").write_text(
                "checks:\n      - name: lint\n        cmd: python -m ruff check .\n", encoding="utf-8")
            guard = {"path": "Project Configuration/process.yaml:2-3"}
            hint = worker().mutation_hint(tree, guard, {"path": "Project Configuration/process.yaml"})
            self.assertIn("2:       - name: lint", hint)
            self.assertIn("3:         cmd: python -m ruff check .", hint)
            self.assertEqual(worker().mutation_hint(tree, guard, {"path": "missing.py"}), "")


class ModelTurnTests(unittest.TestCase):
    def _run(self, step, replies):
        """Drive model_turn(step) with scripted assistant contents; returns (prompts, model_turn(...))."""
        from unittest import mock

        import sofa.implement as impl
        w = worker()
        w.p["steps"] = {step: {"cost": w.bands[0]["name"]}}
        prompts = []

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                prompts.append(messages)
                content = replies[min(len(prompts) - 1, len(replies) - 1)]
                return "receipt", route, 1, 1, [{"finish_reason": "stop",
                                                 "message": {"role": "assistant", "content": content}}]

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, bound, cap):
                return "req-%d" % len(prompts)

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                pass

        w.ledger = Ledger()
        task = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": step, "delivery": True}):
            return prompts, w.model_turn(task, step, {})

    def test_an_empty_assistant_reply_is_reasked_once(self):
        # An intermittent empty completion (finish_reason=stop, content=None) is a formatting slip: re-ask once
        # in the same run instead of failing the step and parking it.
        import json
        prompts, (output, run) = self._run("protect-tests", [
            None, json.dumps({"verdict": "protected", "guards": [], "evidence": "read the diff", "edits": []})])
        self.assertEqual(2, len(prompts))
        self.assertEqual("run-1", run)
        self.assertEqual("assistant", prompts[1][-2]["role"])
        self.assertTrue(prompts[1][-1]["content"].startswith("Your last reply"))
        self.assertEqual("protected", output["verdict"])

    def test_a_reply_missing_a_step_key_is_reasked_then_fails_clean(self):
        # A delivery reply missing one of the step's own keys (criteria) is a slip: name it and re-ask; when the
        # re-ask still drops it, fail with a clear refusal instead of a KeyError in the projection.
        import json
        with self.assertRaisesRegex(Refused, "criteria"):
            self._run("verify-done", [json.dumps({"integrity": "sensors-intact"})])

    def test_malformed_edits_are_rejected_and_reasked_instead_of_crashing(self):
        import json
        good = {"edits": [{"path": "src/sofa/x.py", "old": "a", "new": "b"}]}
        malformed = {"edits": [{"path": "src/sofa/x.py", "old": "a", "new": "b"}, "garbage", "more"]}
        prompts, (output, _run) = self._run("implement", [json.dumps(malformed), json.dumps(good)])
        self.assertEqual(2, len(prompts))
        self.assertIn("edits must be an array", prompts[1][-1]["content"])
        self.assertEqual(output["edits"], good["edits"])

    def test_merge_conflict_is_told_to_reason_concisely(self):
        import json
        prompts, _ = self._run("merge-conflict", [json.dumps(
            {"outcome": "unresolvable", "edits": [], "reason": "cannot reconcile"})])
        self.assertIn("Reason concisely.", prompts[0][1]["content"])

    def test_the_verify_done_context_carries_the_recorded_baseline(self):
        # A criterion that asks a module be green at a base revision is verified against the baseline the runner
        # already ran, so the verify-done context must carry it.
        w = worker()
        w.git = lambda tree, *args: "0" * 40
        w.sources = lambda tree, m: {}
        sofa = {"done_criteria": [], "impl": {"base": "a" * 40,
                                              "baseline": {"passed": True, "revision": "b" * 40}}}
        task = {"id": "sofa-1", "title": "t", "description": "d", "metadata": {"sofa": sofa}}
        ctx = w.context(task, sofa, "verify-done", ".")
        self.assertEqual(ctx["baseline"]["revision"], "b" * 40)

    def test_the_verify_done_context_carries_only_records_bound_to_the_candidate_head(self):
        # The verifier judges verdicts against executed records, so matching-head records are supplied;
        # records bound to another revision are masked like absent records instead of misleading the turn.
        w = worker()
        w.git = lambda tree, *args: "c" * 40
        w.sources = lambda tree, m: {}
        w.test_inventory = lambda tree: []
        w.test_inventory_revision = lambda tree: "c" * 40
        records = {"c1": {"id": "c1", "status": "executed", "exit": 0, "command": "x"}}
        task = {"id": "sofa-1", "title": "t", "description": "d"}
        for stored_head, expected in (("c" * 40, records), ("d" * 40, None)):
            with self.subTest(stored_head=stored_head):
                sofa = {"done_criteria": [], "impl": {
                    "base": "a" * 40, "head": "c" * 40,
                    "criterion_records": {"head": stored_head, "records": records}}}
                task["metadata"] = {"sofa": sofa}
                ctx = w.context(task, sofa, "verify-done", ".")
                self.assertEqual(ctx.get("criterion_records"), expected)

    def test_timeout_logs_request_facts_and_reraises(self):
        from unittest import mock

        import sofa.implement as impl
        w = worker()
        w.p["steps"] = {"implement": {"cost": w.bands[0]["name"]}}
        events, seen = [], {}
        original = TimeoutError("timed out")

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                seen["messages"] = messages
                raise original

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, max_input, cap):
                seen["max_input"] = max_input
                return "req-1"

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                pass

        w.ledger = Ledger()
        w.log = lambda event, **fields: events.append((event, fields))
        task_ = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        context = {"previous_findings": {"a": {}, "b": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": "implement",
                                                   "delivery": True}):
            with self.assertRaises(TimeoutError) as caught:
                w.model_turn(task_, "implement", context)
        self.assertIs(caught.exception, original)
        timeout_events = [fields for event, fields in events if event == "implement.request_timeout"]
        self.assertEqual(1, len(timeout_events))
        fields = timeout_events[0]
        bound = sum(len(m["content"].encode()) + 64 for m in seen["messages"]) + 64
        self.assertEqual("run-1", fields["run"])
        self.assertEqual("implement", fields["step"])
        self.assertIsNone(fields["perspective"])
        self.assertEqual(bound, fields["input_bound"])
        self.assertEqual(w.route("implement")["max_output_tokens"], fields["max_output_tokens"])
        self.assertEqual(seen["max_input"], fields["max_input"])
        self.assertEqual(2, fields["findings_carried"])

    def test_request_log_carries_input_bound_and_provider_tokens(self):
        import json
        from unittest import mock

        import sofa.implement as impl
        w = worker()
        w.p["steps"] = {"protect-tests": {"cost": w.bands[0]["name"]}}
        events, seen = [], {}

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                seen["messages"] = messages
                seen["request"] = request
                reply = {"verdict": "protected", "guards": [], "evidence": "e", "edits": []}
                return "receipt", route, 37, 5, [{"finish_reason": "stop",
                                                  "message": {"role": "assistant",
                                                              "content": json.dumps(reply)}}]

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, max_input, cap):
                seen["max_input"] = max_input
                return "req-1"

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                pass

        w.ledger = Ledger()
        w.log = lambda event, **fields: events.append((event, fields))
        task_ = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": "protect-tests",
                                                   "delivery": True}):
            w.model_turn(task_, "protect-tests", {})
        requests = [fields for event, fields in events if event == "implement.request"]
        self.assertEqual(1, len(requests))
        bound = sum(len(m["content"].encode()) + 64 for m in seen["messages"]) + 64
        self.assertEqual(bound, requests[0]["input_bound"])
        # The booked maximum is the same token estimate of that raw bound, so the logged byte bound
        # and the provider's input tokens are not two halves of different requests.
        self.assertEqual(impl.token_estimate(bound), seen["max_input"])
        self.assertEqual(37, requests[0]["input_tokens"])

    def test_non_timeout_infer_failure_logs_request_and_reraises(self):
        from unittest import mock

        import sofa.implement as impl
        w = worker()
        w.p["steps"] = {"implement": {"cost": w.bands[0]["name"]}}
        events, seen = [], {}
        original = ValueError("provider refused the request")

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                seen["messages"] = messages
                raise original

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, max_input, cap):
                return "req-1"

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                pass

        w.ledger = Ledger()
        w.log = lambda event, **fields: events.append((event, fields))
        task_ = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": "implement",
                                                   "delivery": True}):
            with self.assertRaises(ValueError) as caught:
                w.model_turn(task_, "implement", {})
        self.assertIs(caught.exception, original)
        requests = [fields for event, fields in events if event == "implement.request"]
        self.assertEqual(1, len(requests))
        fields = requests[0]
        bound = sum(len(m["content"].encode()) + 64 for m in seen["messages"]) + 64
        self.assertEqual("run-1", fields["run"])
        self.assertEqual("implement", fields["step"])
        self.assertEqual(bound, fields["input_bound"])
        self.assertIsNone(fields["input_tokens"])
        timeout_events = [payload for event, payload in events if event == "implement.request_timeout"]
        self.assertEqual([], timeout_events)

    def test_not_dispatched_after_begin_request_logs_request_and_defers(self):
        from unittest import mock

        import sofa.implement as impl
        from sofa.gateway import NotDispatched
        w = worker()
        w.p["steps"] = {"implement": {"cost": w.bands[0]["name"]}}
        events, seen = [], {}
        original = NotDispatched("model unavailable")

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                seen["messages"] = messages
                raise original

        class Ledger:
            def __init__(self):
                self.not_sent_requests = []
                self.deferred_requests = []

            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, max_input, cap):
                return "req-1"

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def transaction(self):
                from contextlib import nullcontext
                return nullcontext(self)

            def execute(self, statement, params=()):
                class Cursor:
                    def fetchone(self):
                        return (1,)
                return Cursor()

            def not_sent(self, request):
                self.not_sent_requests.append(request)

            def defer_local_attempt(self, run, exc):
                self.deferred_requests.append((run, exc))

            def cancel(self, run, reason):
                pass

        led = Ledger()
        w.ledger = led
        w.log = lambda event, **fields: events.append((event, fields))
        task_ = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": "implement",
                                                   "delivery": True}):
            with self.assertRaises(NotDispatched) as caught:
                w.model_turn(task_, "implement", {})
        self.assertIs(caught.exception, original)
        requests = [fields for event, fields in events if event == "implement.request"]
        self.assertEqual(1, len(requests))
        fields = requests[0]
        bound = sum(len(m["content"].encode()) + 64 for m in seen["messages"]) + 64
        self.assertEqual("run-1", fields["run"])
        self.assertEqual("implement", fields["step"])
        self.assertEqual(bound, fields["input_bound"])
        self.assertIsNone(fields["input_tokens"])
        timeout_events = [payload for event, payload in events if event == "implement.request_timeout"]
        self.assertEqual([], timeout_events)
        self.assertEqual(["req-1"], led.not_sent_requests)
        self.assertEqual([("run-1", original)], led.deferred_requests)


class VerifyDoneRecordHeadTests(unittest.TestCase):
    """The stale-record refusal compares against the candidate tree HEAD, not the implement commit."""

    def _run(self, candidate, stored_head, implement_head="a" * 40):
        from unittest import mock

        import sofa.implement as impl
        m = {"done_criteria": [dict(id="c9", kind="executable", check="python -m unittest tests.sofa.test_x")],
             "impl": {"head": candidate, "implement_head": implement_head, "protection_head": candidate,
                      "criterion_records": {"head": stored_head,
                                            "records": {"c9": {"id": "c9", "status": "executed",
                                                               "exit": 0, "command": "x"}}},
                      "guard_proofs": [{"criterion": "c9", "proof": "pass"}], "guard_rejections": []}}
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="pass", evidence="suite green")]}
        corrected = []
        w = object.__new__(Worker)
        w.log = lambda *a, **k: None
        w.correct = lambda *a, **k: corrected.append(a) or "implement"
        w.git = lambda tree, *args: candidate if args[-1] == "HEAD" else ""
        w.integrity_boundary = lambda *a: candidate
        w.test_integrity = lambda *a: "sensors-intact"
        with mock.patch.object(impl, "criteria", lambda rows: {r["id"]: r for r in rows}), \
                mock.patch.object(impl, "check_verification", lambda *a, **k: True):
            nxt = w.apply_model_step({"id": "sofa-x"}, m, "verify-done", out, Path(tempfile.mkdtemp()))
        return nxt, corrected

    def test_records_at_the_current_head_are_accepted_when_protection_committed_after_implement(self):
        nxt, corrected = self._run("c" * 40, "c" * 40)
        self.assertEqual(nxt, "verify-quality")
        self.assertEqual(corrected, [])

    def test_records_bound_to_another_head_still_route_a_correction(self):
        nxt, corrected = self._run("c" * 40, "b" * 40)
        self.assertEqual(nxt, "implement")
        self.assertTrue(corrected)
        message = corrected[0][2]
        self.assertIn("b" * 40, message)
        self.assertIn("c" * 40, message)


class UnknownRejectionGuardTests(unittest.TestCase):
    """C3/C6: the rejections a protection or implement turn reads must name their cause and repeat the
    task's permitted files, so the next turn can repair itself from the message alone."""

    def test_unknown_case_rejection_names_the_cause_and_permitted_files(self):
        # C3: an unknown guard case is rejected with a message that separates a module that did not
        # collect (import failure) from a case name absent from a collected module's inventory, and
        # repeats the task's permitted files. The generic pre-change message fails this guard.
        w, t = worker(), task("protect-tests")
        m = t["metadata"]["sofa"]
        m["touchpoints"] = ["sofa/profile.py", "tests/test_profile.py"]
        w.git = lambda *a, **k: "0" * 40
        w.test_inventory = lambda tree: ["tests.sofa.test_profile.ConfigTests.test_pins"]
        out = {"verdict": "protected", "edits": [], "guards": [
            {"case": "tests.sofa.test_ghost.GhostTests.test_x",
             "mutation": {"path": "src/sofa/profile.py", "old": "a", "new": "b"}},
            {"case": "tests.sofa.test_profile.ConfigTests.test_no_such_name",
             "mutation": {"path": "src/sofa/profile.py", "old": "a", "new": "b"}}]}
        self.assertEqual(w.apply_model_step(t, m, "protect-tests", out, None), "protect-tests")
        msg = m["impl"]["last_correction"]
        self.assertIn("did not collect", msg)             # module absent from the inventory
        self.assertIn("absent from the inventory", msg)   # module collected, case name missing
        self.assertIn("GhostTests.test_x", msg)
        self.assertIn("test_no_such_name", msg)
        self.assertIn("sofa/profile.py", msg)

    def test_out_of_scope_rejection_lists_the_permitted_files(self):
        # C6: the implement out-of-scope rejection keeps listing the task's permitted files — the phrase
        # alone does not tell the next turn what it may edit, so the listed set is pinned here too.
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["touchpoints"] = ["sofa/profile.py", "tests/test_profile.py"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "sofa").mkdir()
            (tree / "sofa" / "runner.py").write_text("# existing\n", encoding="utf-8")
            out = {"edits": [{"path": "sofa/runner.py", "old": "old", "new": "new"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "implement")
        msg = m["impl"]["last_correction"]
        self.assertIn("outside the task's permitted files", msg)
        self.assertIn("sofa/profile.py", msg)
        self.assertIn("tests/test_profile.py", msg)


class UnknownCaseMessageTests(unittest.TestCase):
    """The miss/absent split must survive a function-style case id (same dot count as pkg.module.Class)."""

    INVENTORY = ["tests.sofa.test_profile.ConfigTests.test_pins",
                 "unittest.loader._FailedTest.tests.sofa.test_ghost"]

    def test_a_function_style_case_in_an_uncollected_module_says_did_not_collect(self):
        from sofa.implement import unknown_case_message
        message = unknown_case_message(["tests.sofa.test_ghost.test_func"], self.INVENTORY, "src/sofa/x.py")
        self.assertIn("did not collect", message)
        self.assertNotIn("absent from the inventory", message)

    def test_a_function_style_case_in_a_collected_module_is_absent_from_the_inventory(self):
        from sofa.implement import unknown_case_message
        message = unknown_case_message(["tests.sofa.test_profile.test_func"], self.INVENTORY, "src/sofa/x.py")
        self.assertIn("absent from the inventory", message)
        self.assertNotIn("did not collect", message)

    def test_a_package_prefix_from_a_function_style_entry_does_not_hide_a_missed_module(self):
        # A collected function-style id contributes its module, never its bare package. Otherwise a case in a
        # module that failed to import would be told it is merely absent from a sibling that collected fine.
        from sofa.implement import unknown_case_message
        inventory = ["tests.sofa.test_other.test_ok", "unittest.loader._FailedTest.tests.sofa.test_ghost"]
        message = unknown_case_message(["tests.sofa.test_ghost.test_func"], inventory, "src/sofa/x.py")
        self.assertIn("did not collect", message)
        self.assertNotIn("absent from the inventory", message)

    def test_a_class_style_entry_still_marks_its_module_as_collected(self):
        # The Class-style gate must not lose the module of a Class.test id: a function-style case in that module
        # is absent from the inventory, not a module that failed to import.
        from sofa.implement import unknown_case_message
        inventory = ["tests.sofa.test_profile.ConfigTests.test_pins"]
        message = unknown_case_message(["tests.sofa.test_profile.test_func"], inventory, "src/sofa/x.py")
        self.assertIn("absent from the inventory", message)
        self.assertNotIn("did not collect", message)


class GuardGapsTests(unittest.TestCase):
    """C2: guard_gaps names every done criterion with no executed guard proof."""

    def test_guard_gaps_reports_each_criterion_without_a_proof(self):
        m = {"done_criteria": [{"id": "C1"}, {"id": "C2"}]}
        self.assertEqual(guard_gaps(m, [{"criterion": "C1", "case": "X.y", "proof": "pass"}], []),
                         ["criterion C2 has no executed guard proof"])
        self.assertEqual(guard_gaps(m, [{"criterion": "C1"}, {"criterion": "C2"}], []), [])
        # A done_criteria entry the gate cannot read is named, never dropped: silently skipping it would let
        # the gate read an unproved criterion as satisfied.
        self.assertEqual(guard_gaps({"done_criteria": [{"id": "C1"}, "C2"]}, [{"criterion": "C1"}], []),
                         ["done criterion 2 is malformed and cannot be proof-checked"])
        # A stale rejection is a gap of its own, naming the guard the protection step must re-declare.
        stale = guard_gaps({"done_criteria": [{"id": "C1"}]}, [{"criterion": "C1"}],
                           [{"criterion": "C1", "case": "X.y", "reason": "stale-old"}])
        self.assertEqual(len(stale), 1)
        self.assertIn("X.y", stale[0])
        self.assertIn("stale-old", stale[0])


class VerifyDoneGuardGateTests(unittest.TestCase):
    """C5: verify-done refuses a candidate whose guard proofs do not cover every done criterion.

    The refusal happens before check_verification: a candidate whose verification shape would pass must
    still be sent back to the protection step with the missing criterion named, because an unproved
    criterion is an unmet one no matter what the verify-done reply claims.
    """

    def test_verify_done_refuses_when_a_criterion_has_no_proof(self):
        # C1 of C1/C2 is proved; C2 has no executed proof. The reply itself is impeccable - every
        # criterion passes and integrity is intact - so only the guard gap may refuse it, and the
        # correction must name C2 and route to the protection step, never to the implementer.
        w, t = worker(), task("verify-done", ["sofa:q-ready-for-implementation", "sofa:next-verify-done"])
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "C1", "check": "c1", "expected": "ok"},
                              {"id": "C2", "check": "c2", "expected": "ok"}]
        m["impl"] = {"implement_head": "a" * 40,
                     "guard_proofs": [{"criterion": "C1", "case": "tests.t.Guard.test_c1",
                                       "proof": "pass", "detail": "the guard case failed under the mutation"}]}
        w.test_integrity = lambda tree, boundary, head, declared=(): "sensors-intact"
        out = {"integrity": "sensors-intact",
               "criteria": [{"id": "C1", "verdict": "pass", "evidence": "ok"},
                            {"id": "C2", "verdict": "pass", "evidence": "ok"}]}
        self.assertEqual(w.apply_model_step(t, m, "verify-done", out, None), "protect-tests")
        message = m["impl"]["last_correction"] or ""
        self.assertIn("C2", message)                        # the missing criterion is named
        # A repeated no-progress guard state goes to the referee first and preserves work instead of
        # parking in failed-work or charging the candidate correction budget.
        m["impl"]["corrections"] = w.correction_limit(m)
        self.assertEqual(w.apply_model_step(t, m, "verify-done", out, None), "referee")
        self.assertNotIn("park_reason", m)
        self.assertEqual(m["impl"]["corrections"], w.correction_limit(m))
        # Repeating the same referee question escalates process review instead of a task gate.
        self.assertIsNone(w.apply_model_step(t, m, "verify-done", out, None))
        self.assertIn("process_review", m["impl"])
        self.assertNotIn("decision", m)


class BookTokensTests(unittest.TestCase):
    """c4-implement-books-tokens: one Worker.model_turn logs implement.request input_bound
    as the raw byte sum and books the ledger request in tokens - max_input must equal
    token_estimate(input_bound) and stay below input_bound. The pinned call is
    Worker.model_turn's `self.ledger.begin_request(run, route, token_estimate(bound), cap)`."""

    def test_worker_turn_logs_raw_bytes_and_books_tokens(self):
        import json
        from unittest import mock

        import sofa.implement as impl
        from sofa.gateway import token_estimate
        w = worker()
        w.p["steps"] = {"protect-tests": {"cost": w.bands[0]["name"]}}
        recorded, logged = {}, []

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap, **kw):
                recorded["messages"] = messages
                reply = {"verdict": "protected", "guards": [], "evidence": "e", "edits": []}
                return "receipt", route, 1, 1, [{"finish_reason": "stop",
                                                 "message": {"role": "assistant",
                                                             "content": json.dumps(reply)}}]

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, max_input, cap):
                recorded["max_input"] = max_input
                return "req-1"

            def settle(self, *args):
                pass

            def get(self, run):
                return {"state": "reserved"}

            def cancel(self, run, reason):
                pass

        w.ledger = Ledger()
        w.log = lambda event, **fields: logged.append((event, fields)) if event == "implement.request" else None
        task_ = {"id": "sofa-1", "priority": 0, "metadata": {"sofa": {}}}
        with mock.patch("sofa.project_planner.StaticModel", Gateway), \
                mock.patch.object(impl, "bundle_for_step",
                                  lambda *a, **k: {"prompt": "do the step", "step": "protect-tests",
                                                   "delivery": True}):
            w.model_turn(task_, "protect-tests", {})
        event, fields = logged[0]
        # Worker.model_turn's assembly: 64 bytes of per-message framing for each message plus 64 for the
        # request envelope. The log names this raw byte sum; only the ledger converts it to tokens.
        raw = sum(len(m["content"].encode()) + 64 for m in recorded["messages"]) + 64
        self.assertEqual(event, "implement.request")
        self.assertEqual(fields["input_bound"], raw)              # the log keeps raw bytes
        booked = recorded["max_input"]                            # what begin_request was handed
        self.assertEqual(booked, token_estimate(fields["input_bound"]))
        self.assertLess(booked, fields["input_bound"])            # tokens, not the raw byte sum

    def test_token_estimate_refuses_a_negative_or_non_int_byte_count(self):
        # The named refusal is pinned by its exact message, per the project convention: a future caller
        # misuse surfaces the same text instead of a drifted one.
        from sofa.gateway import token_estimate
        import diwan
        import sofa.implement as impl
        self.assertIs(impl.token_estimate, token_estimate)
        self.assertFalse(hasattr(diwan, "token_estimate"))
        for bad in (-1, 1.5, "12", True, None):
            with self.subTest(bad=bad):
                with self.assertRaises(Refused) as caught:
                    token_estimate(bad)
                self.assertEqual(str(caught.exception),
                                 "token estimate needs a non-negative byte count")
        self.assertEqual(token_estimate(0), 0)
        self.assertEqual(token_estimate(3), 2)
        self.assertEqual(token_estimate(4), 2)
        self.assertEqual(token_estimate(5), 3)


class CheckBuildGuardGateTests(unittest.TestCase):
    """C4: check-build routes a stale guard rejection to protect-tests, keeps the rejected record out of
    guard_proofs, and names criterion, case, path and HEAD sha while asking for a wrong_change re-declaration."""

    def _git_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(tree)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tree), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "--allow-empty", "-qm", "base"], check=True, capture_output=True)
        return tree

    def test_check_build_routes_stale_guard_to_protect_tests(self):
        store = FakeStore()
        w = worker(store)
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        head = "f" * 40
        w.git = lambda tree, *args: head
        case = ("tests.sofa.test_implement.GuardGapsTests"
                ".test_guard_gaps_reports_each_criterion_without_a_proof")
        record = {"criterion": "C4", "case": case, "path": "src/sofa/implement.py", "proof": "rejected",
                  "reason": "stale-old", "head_excerpt": "980: def advance"}

        def fake_prove(tree, m, rejected=None):
            if rejected is None:
                return [record]
            rejected.append(record)
            return []

        w.prove_guards = fake_prove
        t = task("check-build", ["sofa:q-ready-for-implementation", "sofa:next-check-build"])
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "C4", "artifact": "src/sofa/implement.py",
                               "check": "route the stale guard", "expected": "protect-tests"}]
        m["impl"] = {"tree": str(self._git_tree()),
                     "guards": [{"case": case,
                                 "mutation": {"path": "src/sofa/implement.py", "old": "a", "new": "b"}}]}
        self.assertEqual(w.advance(t), "protect-tests")
        self.assertEqual(m["impl"]["guard_proofs"], [])          # no rejected record in the proofs
        self.assertEqual([r["case"] for r in m["impl"]["guard_rejections"]], [case])
        message = m["impl"]["last_correction"]
        self.assertIn("C4", message)
        self.assertIn(case, message)
        self.assertIn("src/sofa/implement.py", message)
        self.assertIn(head, message)                             # the HEAD sha the refusal was recorded at
        self.assertIn("wrong_change", message)                   # the repair is a re-declaration, not a copy
        self.assertNotIn("980: def advance", message)            # the stored excerpt is never echoed back
        self.assertIn("sofa:next-protect-tests", store.calls[0]["add"])


class CheckBuildMessageBoundTests(unittest.TestCase):
    """The check-build correction stays whole inside correct()'s reason[:1500] store bound: one budget governs the
    proof, gap and stale sections, entries are never cut mid-line, and no empty segment is joined."""

    def _worker(self):
        store = FakeStore()
        w = worker(store)
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.run_checks = lambda tree: {"passed": True, "checks": [
            {"name": "unit-tests", "passed": True, "failures": []}]}
        w.git = lambda tree, *args: "f" * 40
        return w, store

    def _tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(tree)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(tree), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "--allow-empty", "-qm", "base"], check=True, capture_output=True)
        return tree

    def _check_build(self, w, records, criteria_ids):
        def fake_prove(tree, m, rejected=None):
            if rejected is not None:
                rejected.extend(records)
            return []
        w.prove_guards = fake_prove
        t = task("check-build", ["sofa:q-ready-for-implementation", "sofa:next-check-build"])
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": i} for i in criteria_ids]
        m["impl"] = {"tree": str(self._tree()),
                     "guards": [{"case": str((r if isinstance(r, dict) else {}).get("case") or "X.test_00"),
                                 "mutation": {"path": "src/sofa/implement.py", "old": "a", "new": "b"}}
                                for r in records]}
        return w.advance(t), m

    def test_a_refused_rev_parse_degrades_to_unknown_without_raising(self):
        # The HEAD sha is load-bearing for the re-declaration; a refused rev-parse must still produce a message
        # instead of crashing the gate, and this branch had no executed sensor.
        w, _ = self._worker()

        def refuse(tree, *args):
            raise Refused("git rev-parse exited 128")
        w.git = refuse
        record = {"criterion": "C4", "case": "X.test_y", "path": "src/sofa/implement.py",
                  "reason": "stale-old", "head_excerpt": "980: def advance"}
        message = w.stale_guard_failures(".", [record])
        self.assertIn("at head unknown", message)
        self.assertIn("wrong_change", message)               # the repair is a re-declaration
        self.assertNotIn("980: def advance", message)        # the stored excerpt is never echoed back

    def test_the_overflow_tail_keeps_whole_case_names_inside_the_bound(self):
        # The tail branch was established only by reading; a miscounted tail or an entry cut mid-name would
        # have shipped silently.
        w, _ = self._worker()
        # Ten records: the entries no longer carry an excerpt, so a realistic count has to be larger before the
        # join overflows the limit and the whole-name tail runs.
        names = ["X.test_%02d" % i for i in range(10)]
        message = w.stale_guard_failures(".", [
            {"criterion": "C%d" % i, "case": name, "path": "src/sofa/implement.py",
             "reason": "stale-old", "head_excerpt": "y" * 300} for i, name in enumerate(names)])
        self.assertLessEqual(len(message), 1500)
        self.assertIn("more stale guard(s)", message)
        found = re.findall(r"X\.test_\d+", message)
        self.assertTrue(found)
        self.assertEqual(set(found) - set(names), set())      # never a truncated case id
        self.assertIn(names[0], message)                     # the first entry keeps its own case name
        self.assertIn("wrong_change", message)               # the repair asks for a re-declaration
        self.assertNotIn("copy the head lines exactly", message)

    def test_the_combined_correction_names_every_gap_once_inside_the_bound(self):
        # The joined proof, gap and stale sections share correct()'s 1500 store bound: the gap lines survive
        # whole, each stale rejection is named once, and the message fits without a mid-entry cut.
        w, store = self._worker()
        records = [{"criterion": "C%d" % i, "case": "X.test_%02d" % i, "path": "src/sofa/implement.py",
                    "proof": "rejected", "reason": "stale-old", "head_excerpt": "z" * 300}
                   for i in range(5)]
        nxt, m = self._check_build(w, records, ["C%d" % i for i in range(5)])
        self.assertEqual(nxt, "protect-tests")
        message = m["impl"]["last_correction"]
        self.assertLessEqual(len(message), 1500)
        self.assertIn("C4 has no executed guard proof", message)   # a whole gap line survives
        # Every stale case is named whole and exactly once: the entries no longer carry an excerpt, so this
        # budget names all five instead of dropping a tail, and no case id is cut or duplicated.
        for record in records:
            self.assertEqual(message.count(record["case"]), 1)
        self.assertIn("wrong_change", message)
        self.assertNotIn(" is stale: ", message)                    # no bare duplicate rejection lines
        self.assertEqual([r["case"] for r in m["impl"]["guard_rejections"]],
                         [r["case"] for r in records])

    def test_a_malformed_rejection_joins_no_empty_segment(self):
        # A truthy rejection list holding no dict record used to append the empty stale section, leaving a bare
        # separator; the malformed record is still named by the gap line.
        w, store = self._worker()
        nxt, m = self._check_build(w, ["not-a-record"], ["C4"])
        self.assertEqual(nxt, "protect-tests")
        message = m["impl"]["last_correction"]
        self.assertNotIn("stale guard proof", message)
        self.assertNotIn("| |", message)
        self.assertFalse(message.startswith(" | "))
        self.assertIn("guard rejection 1 is malformed and cannot be read", message)


class DeclareTimeFreshnessTests(unittest.TestCase):
    """D4: a guard mutation whose old does not occur exactly once at head is refused at declare time with the
    head excerpt, instead of being stored and failing later as an ambiguous edit."""

    CASE = "tests.sofa.test_implement.EditTests.test_safe_path_rejects_traversal_and_absolute"

    def _worker(self):
        w = worker()
        w.git = lambda *a, **k: "0" * 40
        w.test_inventory = lambda tree: [self.CASE]
        w.test_inventory_revision = lambda tree: "0" * 40
        return w

    def _case(self, old, path="src/sofa/implement.py"):
        t = task("protect-tests")
        m = t["metadata"]["sofa"]
        m["touchpoints"] = ["src/sofa/implement.py", "tests/sofa/test_implement.py"]
        out = {"verdict": "protected", "edits": [], "evidence": "declared",
               "guards": [{"criterion": "D4", "case": self.CASE, "path": "tests/sofa/test_implement.py",
                           "wrong_change": "an unproven guard", "evidence": "declared",
                           "mutation": {"path": path, "old": old, "new": "x"}}]}
        return t, m, out

    def _tree(self, body="def f():\n    return 1\n"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "src" / "sofa").mkdir(parents=True)
        (tree / "src" / "sofa" / "implement.py").write_text(body, encoding="utf-8")
        return tree

    def test_a_zero_occurrence_preimage_falls_back_to_differential_proof(self):
        tree = self._tree()
        t, m, out = self._case("STALE PREIMAGE")
        m.setdefault("impl", {})["last_correction"] = "guard proof failed: A9"
        self.assertEqual(self._worker().apply_model_step(t, m, "protect-tests", out, tree), "implement")
        self.assertIsNone(m["impl"].get("last_correction"))
        self.assertEqual([g["case"] for g in m["impl"]["guards"]], [self.CASE])

    def test_an_ambiguous_preimage_falls_back_to_differential_proof(self):
        tree = self._tree("x = 1\nx = 1\n")
        t, m, out = self._case("x = 1")
        self.assertEqual(self._worker().apply_model_step(t, m, "protect-tests", out, tree), "implement")
        self.assertIsNone(m["impl"].get("last_correction"))
        self.assertEqual([g["case"] for g in m["impl"]["guards"]], [self.CASE])

    def test_an_exactly_once_preimage_is_accepted(self):
        tree = self._tree()
        t, m, out = self._case("    return 1\n")
        self.assertEqual(self._worker().apply_model_step(t, m, "protect-tests", out, tree), "implement")
        self.assertEqual([g["case"] for g in m["impl"]["guards"]], [self.CASE])
        self.assertIsNone(m["impl"].get("last_correction"))

    def test_a_new_file_mutation_is_allowed(self):
        tree = self._tree()
        t, m, out = self._case("anything", path="src/sofa/new_module.py")
        self.assertEqual(self._worker().apply_model_step(t, m, "protect-tests", out, tree), "implement")

    def test_every_stale_mutation_declaration_falls_back_without_a_correction_loop(self):
        tree = self._tree("x = 1\n")
        t, m, out = self._case("STALE PREIMAGE")
        out["guards"] = [dict(out["guards"][0],
                              mutation={"path": "src/sofa/implement.py", "old": "STALE %d" % i, "new": "x"})
                         for i in range(1)]
        self.assertEqual(self._worker().apply_model_step(t, m, "protect-tests", out, tree), "implement")
        self.assertEqual([g["case"] for g in m["impl"]["guards"]], [self.CASE])
        self.assertIsNone(m["impl"].get("last_correction"))


class StaleGuardFailuresRepairTests(unittest.TestCase):
    """C2/C3: the stale_guard_failures refusal asks for a wrong_change re-declaration, never a preimage copy.

    Names carry the `-k stale_guard_failures` pattern. Red until implement: the function still appends
    "copy the head lines exactly" and the excerpt (src/sofa/implement.py:1494-1505).
    """

    RECORD = {"path": "src/sofa/implement.py", "reason": "stale-old",
              "head_excerpt": "1: def stale_guard_failures"}

    def _message(self, records):
        w = worker()
        w.git = lambda *a, **k: "f" * 40
        return w.stale_guard_failures(".", records)

    def test_stale_guard_failures_one_record_asks_for_wrong_change_not_a_preimage_copy(self):
        # C3: one record names criterion, case, path and HEAD sha, asks to re-declare case and
        # wrong_change, and never asks to copy the head lines or carries the stored excerpt.
        message = self._message([{**self.RECORD, "criterion": "C3", "case": "tests.t.Guard.test_one"}])
        for token in ("C3", "tests.t.Guard.test_one", "src/sofa/implement.py", "f" * 40,
                      "re-declare", "wrong_change"):
            self.assertIn(token, message)
        self.assertNotIn("copy the head lines exactly", message)
        self.assertNotIn("1: def stale_guard_failures", message)

    def test_stale_guard_failures_two_records_stay_joined_and_whole_inside_the_bound(self):
        # C2: two records join with " | ", keep whole case ids inside correct()'s 1500-char store
        # bound and carry the same wrong_change ask, with no preimage-copy instruction anywhere.
        message = self._message([{**self.RECORD, "criterion": "C3", "case": "tests.t.Guard.test_one"},
                                 {**self.RECORD, "criterion": "C4", "case": "tests.t.Guard.test_two"}])
        self.assertLessEqual(len(message), 1500)
        self.assertIn(" | ", message)
        for token in ("C3", "tests.t.Guard.test_one", "C4", "tests.t.Guard.test_two", "f" * 40,
                      "wrong_change"):
            self.assertIn(token, message)
        self.assertNotIn("copy the head lines exactly", message)


class StaleGuardMessageTests(unittest.TestCase):
    """The refusal the next protection turn reads names every stale guard inside correct()'s store bound."""

    def test_a_tail_entry_keeps_its_case_name_with_and_without_a_path(self):
        # The parenthesised conditional covers only the path, so an entry without a file still renders its case
        # name: the name is what the next turn must re-declare, the file is only where to copy lines from.
        from sofa.implement import stale_guard_message
        message = stale_guard_message([("tests.a.Guard.test_one", 0, ""),
                                       ("tests.a.Guard.test_two", 0, ""),
                                       ("tests.a.Guard.test_three", 0, "", "src/sofa/x.py"),
                                       ("tests.a.Guard.test_four", 0, "")])
        self.assertIn("tests.a.Guard.test_three (src/sofa/x.py)", message)
        self.assertIn("tests.a.Guard.test_four", message)

    def test_the_overflow_fallback_keeps_whole_case_names_inside_the_bound(self):
        # Long ids plus long excerpts push the two-excerpt plus tail shape past STALE_TOTAL; the fallback then
        # emits one whole name line per refused guard and drops trailing lines, never part of a name.
        from sofa.implement import stale_guard_message
        names = ["tests.sofa.test_implement.Guard.%03d%s" % (i, "x" * 280) for i in range(6)]
        message = stale_guard_message([(name, 0, "head lines\n" * 60) for name in names])
        self.assertLessEqual(len(message), 1500)
        lines = message.splitlines()
        self.assertTrue(1 < len(lines) < len(names))            # the fallback shape, not the excerpt shape
        self.assertNotIn("copy the head lines exactly", message)
        self.assertEqual([line.split(":")[0] for line in lines], names[:len(lines)])   # whole names only

    def test_shown_entries_ask_for_wrong_change_and_never_the_head_excerpt(self):
        # C4: the shown-entries path asks for the wrong_change re-declaration and never copies the head
        # excerpt; the overflow fallback above already pins absence on its own path.
        from sofa.implement import stale_guard_message
        message = stale_guard_message([("tests.a.Guard.test_one", 0, "1: def stale_guard_message", "src/sofa/x.py"),
                                       ("tests.a.Guard.test_two", 0, "", "")])
        self.assertIn("tests.a.Guard.test_one", message)
        self.assertIn("tests.a.Guard.test_two", message)
        self.assertIn("src/sofa/x.py", message)
        self.assertIn("wrong_change", message)
        self.assertNotIn("copy the head lines exactly", message)
        self.assertNotIn("1: def stale_guard_message", message)


class GuardProofCarryGateTests(unittest.TestCase):
    """The guard_proof_carry replay gate: only a same-head, same-digest pass proof is replayed."""

    def _worker(self):
        w = worker()
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        w.git = lambda tree, *args: "c" * 40
        return w

    def test_a_tampered_non_pass_carry_is_ignored_and_only_passes_are_stored(self):
        w = self._worker()
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            ok = g["case"].endswith("test_one")
            return {"case": g["case"], "proof": "pass" if ok else "fail", "detail": "x"}
        w.prove_guard = fake
        w.prove_guards(".", m)
        carry = m["impl"]["guard_proof_carry"]
        self.assertEqual([p["case"] for p in carry["proofs"]], ["tests.t.Guard.test_one"])
        # A carry whose proof is not a pass is never evidence: the guard is proved again on the retry.
        carry["proofs"] = [dict(p, proof="fail") for p in carry["proofs"]]
        out = w.prove_guards(".", m)
        self.assertEqual(calls, cases + cases)
        self.assertEqual([p["case"] for p in out], cases)

    def test_a_matching_carry_replays_the_pass_proof_without_proving_again(self):
        # A resumed pass at the same head with the same declaration must replay the carried pass proof: if the
        # head/digest gate is bypassed the mutation runs twice, and if the replay branch is unreachable the
        # second pass pays every proof again. Neither regression is visible without this case.
        w = self._worker()
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        first = w.prove_guards(".", m)
        self.assertEqual([p["case"] for p in first], cases)

        def unreachable(*a, **k):
            raise AssertionError("a carried pass proof must be replayed, not re-proved")
        w.prove_guard = unreachable
        self.assertEqual(w.prove_guards(".", m), first)
        self.assertEqual(m["impl"]["guard_proof_carry"]["head"], "c" * 40)

    def test_a_moved_head_re_proves_every_guard(self):
        # The carry is keyed by the tree HEAD: a proof taken at another revision proves nothing here, so every
        # guard is proved again and the carry is re-stamped at the new head.
        w = self._worker()
        head = {"value": "c" * 40}
        w.git = lambda tree, *args: head["value"]
        cases = ["tests.t.Guard.test_one", "tests.t.Guard.test_two"]
        m = {"impl": {"guards": [{"case": c} for c in cases]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        w.prove_guards(".", m)
        self.assertEqual(calls, cases)
        head["value"] = "d" * 40
        out = w.prove_guards(".", m)
        self.assertEqual(calls, cases + cases)
        self.assertEqual([p["case"] for p in out], cases)
        self.assertEqual(m["impl"]["guard_proof_carry"]["head"], "d" * 40)

    def test_a_changed_check_command_re_proves_every_guard(self):
        # The carry digest also covers the check command the proof ran, so a changed unit command re-proves
        # instead of replaying a proof of other inputs.
        w = self._worker()
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_one"}]}}
        calls = []

        def fake(tree, g, unit):
            calls.append(g["case"])
            return {"case": g["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        w.prove_guards(".", m)
        w.p["project_checks"]["sofa"]["commands"] = [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "y"}]
        w.prove_guards(".", m)
        self.assertEqual(calls, ["tests.t.Guard.test_one", "tests.t.Guard.test_one"])


class PushAndOpenArgvTests(unittest.TestCase):
    """C2: push_and_open's git argv is pinned through a recording fake git; no real git, no forge call."""

    def test_push_and_open_pushes_the_branch_without_any_force_flag(self):
        branch = "sofa/task-sofa-1"
        w = worker()
        calls = []

        def fake_git(tree, *args):
            calls.append(args)
            return ""
        w.git = fake_git
        w.remote = lambda: None
        w.forge_token = lambda: None
        info = w.push_and_open({"id": "sofa-1"},
                               {"impl": {"branch": branch, "base": "b" * 40}}, "tree", "c" * 40)
        self.assertFalse(info["opened"])          # falsy remote/token: the forge path exits early
        self.assertEqual(calls, [("-c", "core.sshCommand=ssh -F /dev/null", "push", "--quiet",
                                  "-u", "origin", branch)])
        self.assertFalse(any("--force" in str(arg) for arg in calls[0]))

    def test_force_push_is_refused_by_the_git_wrapper(self):
        w = worker()
        with self.assertRaises(Refused):
            w.git("tree", "push", "--force", "origin", "HEAD:refs/heads/main")
        with self.assertRaises(Refused):
            w.git("tree", "-c", "core.sshCommand=ssh -F /dev/null", "push", "--quiet",
                  "--force-with-lease=refs/heads/sofa/task-x:" + "a" * 40, "origin", "HEAD:refs/heads/sofa/task-x")
        with self.assertRaises(Refused):
            w.git("tree", "push", "-f", "origin", "HEAD:refs/heads/sofa/task-x")


class WorkerConstructionTests(unittest.TestCase):
    """The constructor keeps the step path strict and defaults only the step log."""

    def test_a_missing_step_path_fails_and_the_log_defaults(self):
        # The protected stamp sensor builds a Worker with ten arguments and an explicit step path ("x"),
        # so no falsy-path branch is needed. Pin the strict path: a forgotten step path must fail at
        # construction, never redirect step artifacts to the working directory. The defaulted log is the
        # one relaxation a partial construction needs, and it is a no-op writer.
        with self.assertRaises(TypeError):
            Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", None)
        partial = Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", "x")
        self.assertEqual(partial.path, Path("x"))
        self.assertIsNone(partial.log("implement.request", run="run-1"))
        self.assertEqual(Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", "step.jsonl").path,
                         Path("step.jsonl"))


class BroadCatchSiteTests(unittest.TestCase):
    """Review finding 17da7123: a broad catch is allowed only at the sites the module already carries.

    ``tests/sofa/test_implement_git_catch_pin.py`` matches a caught type by its normalized text, so its
    ``Exception`` entry cannot tell the module's existing broad handlers from a new one placed around a
    Worker.git call. This pin closes that from the caller side: every broad handler is enumerated with the
    scope that carries it, so a caller catch widened to ``except Exception:`` lands at a new site and fails
    here until a maintainer adds that site deliberately.
    """

    # One entry per broad handler at head, sorted, so a removed handler is a deliberate edit too.
    SITES = ["Worker.context -> Exception",
             "Worker.context -> Exception",
             "Worker.finalize -> Exception",
             "Worker.model_turn -> Exception",
             "Worker.model_turn -> Exception",
             "Worker.project_memory -> Exception",
             "Worker.store_metadata -> Exception"]

    @staticmethod
    def broad_handlers(source):
        """(scope path, caught type) for every handler that catches Exception, BaseException or nothing."""
        found = []

        def walk(node, path):
            for child in ast.iter_child_nodes(node):
                here = (path + [child.name]
                        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else path)
                if isinstance(child, ast.ExceptHandler):
                    caught = "bare" if child.type is None else " ".join(ast.unparse(child.type).split())
                    if child.type is None or "Exception" in caught:
                        found.append(".".join(here) + " -> " + caught)
                walk(child, here)

        walk(ast.parse(source), [])
        return found

    def test_a_broad_catch_stays_at_the_enumerated_sites(self):
        import sofa.implement
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        self.assertEqual(sorted(self.broad_handlers(source)), self.SITES,
                         "a broad catch appeared or moved: an Exception-form caller catch would swallow the "
                         "Refused channel exactly as a raw OSError catch would")

    def test_no_broad_catch_wraps_a_git_call(self):
        import sofa.implement
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Try):
                body = " ".join(ast.unparse(part) for part in node.body)
                broad = [h for h in node.handlers
                         if h.type is None or "Exception" in " ".join(ast.unparse(h.type).split())]
                if broad and ".git(" in body:
                    self.fail("a broad catch wraps a git call: Worker.git turns a spawn failure into Refused, "
                              "so the refusal channel must be caught as Refused")


class GitCatchPinSensingTests(unittest.TestCase):
    """Review finding e5a1c3d7: the AST pin's own red path is exercised, not only reasoned about."""

    def test_an_alias_spelled_widened_catch_is_not_a_pinned_form(self):
        # The line-scan predecessor was blind to a tuple wrapped across lines naming an alias. Drive the pin's
        # own normalization over that spelling: the widened form must fall outside PINNED (so the pin fails on
        # it) while the refusal channel itself stays accepted. Formatting-independent, so a tuple spelled
        # differently by ast.unparse still proves the mechanism.
        from tests.sofa.test_implement_git_catch_pin import PINNED, spelled
        source = ("try:\n    pass\nexcept (Refused,\n        _SPAWN_ERRORS):\n    pass\n"
                  "try:\n    pass\nexcept Refused:\n    pass\n")
        handlers = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ExceptHandler)]
        self.assertEqual(len(handlers), 2)
        widened = [spelled(h) for h in handlers if "_SPAWN_ERRORS" in spelled(h)]
        self.assertEqual(len(widened), 1)
        self.assertNotIn(widened[0], PINNED,
                         "the alias-spelled widened catch must fall outside the pin's allowlist")
        self.assertIn("Refused", PINNED)


class NoOpAcknowledgementTests(unittest.TestCase):
    """Implement may advance without edits only with concrete file evidence for every done criterion."""

    def _tree(self, tmp):
        tree = Path(tmp)
        (tree / "src").mkdir()
        (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
        return tree

    def test_valid_acknowledgement_advances_without_edits(self):
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            out = {"edits": [], "criteria": [
                {"id": "c1", "evidence": "src/x.py:1 already carries the change"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "check-build")
            self.assertEqual(m["impl"]["acknowledgement"]["criteria"], out["criteria"])
            self.assertIsNone(m["impl"].get("last_correction"))

    def test_no_edit_without_evidence_is_rejected(self):
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(w.apply_model_step(t, m, "implement", {"edits": []}, self._tree(tmp)), "implement")
            self.assertIn("no edits", m["impl"]["last_correction"])
            self.assertNotIn("acknowledgement", m["impl"])

    def test_acknowledgement_citing_missing_file_is_rejected(self):
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            out = {"edits": [], "criteria": [{"id": "c1", "evidence": "src/missing.py:1 satisfies it"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, self._tree(tmp)), "implement")
            self.assertIn("no existing file", m["impl"]["last_correction"])

    def test_acknowledgement_must_name_every_done_criterion(self):
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}, {"id": "c2"}]
        with tempfile.TemporaryDirectory() as tmp:
            out = {"edits": [], "criteria": [{"id": "c1", "evidence": "src/x.py:1 is enough"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, self._tree(tmp)), "implement")
            self.assertIn("missing done criteria: c2", m["impl"]["last_correction"])

    def test_model_output_validator_accepts_shaped_acknowledgement_and_rejects_bare_empty(self):
        t = task("implement")
        t["metadata"]["sofa"]["done_criteria"] = [{"id": "c1"}]
        good = {"edits": [], "criteria": [{"id": "c1", "evidence": "src/x.py:1"}]}
        self.assertIsNone(validate_model_output("implement", good, t, {}))
        with self.assertRaises(ValueError):
            validate_model_output("implement", {"edits": []}, t, {})


class NoopValidationTests(unittest.TestCase):
    def _task(self):
        t = task("implement")
        t["metadata"]["sofa"]["done_criteria"] = [{"id": "C1"}, {"id": "C2"}]
        return t

    def _out(self, **update):
        out = {"edits": [], "noop": [
            {"id": "C1", "path": "src/sofa/implement.py", "line": 10, "excerpt": "def validate"},
            {"id": "C2", "path": "tests/sofa/test_implement.py", "line": 20, "excerpt": "assert True"}]}
        out.update(update)
        return out

    def test_accepts_a_noop_block_covering_every_linked_criterion(self):
        self.assertIsNone(validate_model_output("implement", self._out(), self._task(), {}))

    def test_accepts_a_noop_entry_that_matches_the_head_line(self):
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}]},
                self._out(noop=[{"id": "C1", "path": "src/x.py", "line": 1, "excerpt": "x = 1"}]),
                tree)
        self.assertIsNone(problem)

    def test_rejects_a_noop_entry_citing_a_missing_file(self):
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}]},
                self._out(noop=[{"id": "C1", "path": "src/missing.py", "line": 1, "excerpt": "x"}]),
                tree)
        self.assertIn("no existing file", problem)

    def test_rejects_a_noop_entry_that_does_not_match_the_head_line(self):
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}]},
                self._out(noop=[{"id": "C1", "path": "src/x.py", "line": 1, "excerpt": "y = 2"}]),
                tree)
        self.assertIn("does not match head content", problem)

    def test_apply_step_refuses_a_noop_entry_the_head_cannot_confirm(self):
        # The tree-backed check is load-bearing only if the Worker hands the tree in: the other noop cases call
        # implement_acknowledgement_problem directly, so without this case a production edit that dropped
        # `tree` from apply_model_step's call would leave every noop sensor green while fabrication passed.
        w, t = worker(), self._task()
        m = t["metadata"]["sofa"]
        for label, entry in (
                ("missing file", {"id": "C1", "path": "src/missing.py", "line": 1, "excerpt": "x"}),
                ("excerpt not at head", {"id": "C1", "path": "src/x.py", "line": 1, "excerpt": "z = 9"})):
            with self.subTest(label=label):
                m.pop("impl", None)
                with tempfile.TemporaryDirectory() as tmp:
                    tree = Path(tmp)
                    (tree / "src").mkdir()
                    (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
                    out = self._out(noop=[entry, {"id": "C2", "path": "src/x.py", "line": 1,
                                                  "excerpt": "x = 1"}])
                    self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "implement")
                self.assertIn("noop", m["impl"]["last_correction"])
                self.assertNotIn("acknowledgement", m["impl"])

    def test_apply_step_advances_on_a_noop_block_confirmed_at_head(self):
        # The accept half of the same wiring: a noop block whose every row matches real head content advances
        # the item without edits, and the recorded acknowledgement carries the noop block the runner checked.
        w, t = worker(), self._task()
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "tests").mkdir()
            (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
            (tree / "tests" / "t.py").write_text("y = 2\n", encoding="utf-8")
            out = self._out(noop=[{"id": "C1", "path": "src/x.py", "line": 1, "excerpt": "x = 1"},
                                  {"id": "C2", "path": "tests/t.py", "line": 1, "excerpt": "y = 2"}])
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "check-build")
        self.assertEqual(m["impl"]["acknowledgement"]["noop"], out["noop"])
        self.assertIsNone(m["impl"].get("last_correction"))

    def test_rejects_edits_empty_without_a_noop_block(self):
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", {"edits": []}, self._task(), {})
        self.assertIn("no edits", str(caught.exception))

    def test_rejects_a_malformed_noop_block_with_its_own_message(self):
        for noop in ("not a list", []):
            with self.subTest(noop=noop):
                with self.assertRaises(ValueError) as caught:
                    validate_model_output("implement", self._out(noop=noop), self._task(), {})
                self.assertIn("noop block that is not a nonempty array", str(caught.exception))
                self.assertIn("JSON array of {id, path, excerpt} objects", str(caught.exception))
                self.assertNotIn("return the edits the criteria require", str(caught.exception))

    def test_rejects_a_noop_entry_that_is_not_an_object(self):
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", self._out(noop=["x"]), self._task(), {})
        self.assertIn("noop entry must be an object", str(caught.exception))

    def test_rejects_a_noop_entry_missing_a_required_field(self):
        base = {"id": "C1", "path": "src/sofa/implement.py", "line": 10, "excerpt": "def validate"}
        cases = []
        for key in ("id", "path", "excerpt"):
            entry = dict(base)
            entry.pop(key)
            cases.append((key + " missing", entry))
        for value in (0, True, "12", -1):
            cases.append(("line %r" % (value,), dict(base, line=value)))
        cases.append(("blank path", dict(base, path=" ")))
        cases.append(("blank excerpt", dict(base, excerpt=" ")))
        for label, entry in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    validate_model_output("implement", self._out(noop=[entry]), self._task(), {})

    def test_accepts_noop_by_content_when_line_is_missing_or_stale(self):
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "src" / "x.py").write_text("first\nsecond x = 1\nthird\n", encoding="utf-8")
            for entry in ({"id": "C1", "path": "src/x.py", "excerpt": "x = 1"},
                          {"id": "C1", "path": "src/x.py", "line": 99, "excerpt": "x = 1"}):
                with self.subTest(entry=entry):
                    problem = implement_acknowledgement_problem(
                        {"done_criteria": [{"id": "C1"}]}, self._out(noop=[entry]), tree)
                    self.assertIsNone(problem)

    def test_rejects_an_unknown_criterion_id(self):
        out = self._out(noop=[{"id": "C9", "path": "src/sofa/implement.py", "line": 1, "excerpt": "x"}])
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", out, self._task(), {})
        self.assertIn("unknown done criterion", str(caught.exception))

    def test_rejects_a_noop_block_that_misses_a_linked_criterion(self):
        out = self._out(noop=[{"id": "C1", "path": "src/sofa/implement.py", "line": 1, "excerpt": "x"}])
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", out, self._task(), {})
        self.assertIn("missing done criteria: C2", str(caught.exception))


    def test_rejects_a_noop_entry_citing_an_unsafe_path(self):
        # The unsafe-path refusal is fail-closed: a noop row may not cite a file outside the head tree, so a
        # refactor that drops the clause must go red here instead of accepting fabricated citation evidence.
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
            for path in ("../secret.py", "/etc/passwd", "src/.git/config"):
                with self.subTest(path=path):
                    problem = implement_acknowledgement_problem(
                        {"done_criteria": [{"id": "C1"}]},
                        self._out(noop=[{"id": "C1", "path": path, "line": 1, "excerpt": "x"}]),
                        tree)
                    self.assertIn("cites an unsafe path", problem)

    def test_rejects_a_noop_entry_citing_a_symlink(self):
        # The link's target holds the excerpt, so following the link would accept it; the tree argument must
        # refuse the symlink itself rather than read through it.
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "real.py").write_text("x = 1\n", encoding="utf-8")
            (tree / "link.py").symlink_to(tree / "real.py")
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}]},
                self._out(noop=[{"id": "C1", "path": "link.py", "line": 1, "excerpt": "x = 1"}]),
                tree)
        self.assertIn("no existing file", problem)

    def test_rejects_a_noop_entry_citing_an_unreadable_file(self):
        # An undecodable file is refused by the _READ_ERRORS branch, not raised past the validator.
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "bad.py").write_bytes(b"\xff\xfe\x00")
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}]},
                self._out(noop=[{"id": "C1", "path": "bad.py", "line": 1, "excerpt": "x"}]),
                tree)
        self.assertIn("unreadable file", problem)

    def test_rejects_a_reply_that_carries_both_a_noop_block_and_a_criteria_array(self):
        # The noop block is the evidence the runner checks; a criteria array beside it was stored unchecked.
        # The combination is refused, so nothing the validator never read reaches the acknowledgement record.
        from sofa.implement import implement_acknowledgement_problem
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "x.py").write_text("x = 1\n", encoding="utf-8")
            noop = [{"id": "C1", "path": "x.py", "line": 1, "excerpt": "x = 1"},
                    {"id": "C2", "path": "x.py", "line": 1, "excerpt": "x = 1"}]
            out = self._out(noop=noop, criteria=[{"id": "C1", "evidence": "src/nowhere.py:1 fabricated"}])
            problem = implement_acknowledgement_problem(
                {"done_criteria": [{"id": "C1"}, {"id": "C2"}]}, out, tree)
        self.assertIn("both a noop block and a criteria array", problem)
        # The same refusal reaches the model through validate_model_output, so the reply is re-asked there too.
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", out, self._task(), {})
        self.assertIn("both a noop block and a criteria array", str(caught.exception))

    def test_apply_step_corrects_a_reply_carrying_both_a_noop_block_and_criteria(self):
        # The accept path must never record the unchecked array: a combined reply is a correction, and no
        # acknowledgement is stored until a reply carries the noop block alone.
        w, t = worker(), self._task()
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "x.py").write_text("x = 1\n", encoding="utf-8")
            out = self._out(noop=[{"id": "C1", "path": "x.py", "line": 1, "excerpt": "x = 1"},
                                  {"id": "C2", "path": "x.py", "line": 1, "excerpt": "x = 1"}],
                            criteria=[{"id": "C1", "evidence": "src/nowhere.py:1 fabricated"}])
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "implement")
        self.assertIn("both a noop block and a criteria array", m["impl"]["last_correction"])
        self.assertNotIn("acknowledgement", m["impl"])


class NoopEvidenceGuards(unittest.TestCase):
    """Regression sensors for the runner-validated noop advance (criteria C1-C3).

    Written before the branch rewrite exists: recording impl["noop"], the
    recorded-implement_head requirement and the citation_gaps rejection are
    contracts the base revision does not satisfy yet, so these cases are red
    until the implement step lands the change.
    """

    def _tree(self, tmp):
        tree = Path(tmp)
        (tree / "src").mkdir()
        (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "base"]):
            subprocess.run(["git", *args], cwd=str(tree), check=True, capture_output=True)
        return tree

    def _head(self, tree):
        return subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_c1_noop_advance_with_a_recorded_implement_head_records_impl_noop(self):
        # C1: a recorded implement_head plus valid per-criterion noop evidence advances
        # to check-build, commits nothing, and the runner records the block on
        # impl["noop"].
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            head = self._head(tree)
            m["impl"] = {"implement_head": head}
            out = {"edits": [],
                   "noop": [{"id": "c1", "path": "src/x.py", "line": 1, "excerpt": "x = 1"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "check-build")
            self.assertIsNone(m["impl"].get("last_correction"))
            self.assertEqual(m["impl"]["noop"], out["noop"])
            self.assertEqual(self._head(tree), head)   # the noop advance commits nothing

    def test_c1_the_first_turn_noop_reply_is_corrected(self):
        # Design promise: the noop advance needs a recorded implement_head, so a first
        # turn cannot claim the candidate head already satisfies the criteria.
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            out = {"edits": [],
                   "noop": [{"id": "c1", "path": "src/x.py", "line": 1, "excerpt": "x = 1"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "implement")
        self.assertTrue(m["impl"]["last_correction"])

    def test_c2_empty_edits_without_a_noop_block_correct_with_the_named_message(self):
        # C2: an empty-edits reply with no noop block is corrected; the correction says
        # the reply returned no edits and no longer advertises the removed legacy
        # criteria-array acknowledgement.
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            self.assertEqual(w.apply_model_step(t, m, "implement", {"edits": []}, tree), "implement")
        message = m["impl"]["last_correction"]
        self.assertIn("implement returned no edits", message)
        self.assertNotIn("criteria array", message)

    def test_c3_the_validator_rejects_a_noop_citation_absent_from_the_head(self):
        # C3: absent citations surface through citation_gaps, so a noop row citing a
        # path the head does not hold is rejected naming the bad citation.
        t = task("implement")
        t["metadata"]["sofa"]["done_criteria"] = [{"id": "c1"}]
        out = {"edits": [],
               "noop": [{"id": "c1", "path": "src/absent.py", "line": 1, "excerpt": "x"}]}
        context = {"citation_gaps": {"src/absent.py": "cited but absent at base revision"}}
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", out, t, context)
        self.assertIn("src/absent.py", str(caught.exception))

    def test_c3_the_refusal_names_the_base_revision_not_the_head(self):
        # citation_gaps is a base-revision fact: the cited path may exist at the recorded implement_head, so a
        # refusal claiming absence at head tells the next turn a fact the check never established.
        t = task("implement")
        t["metadata"]["sofa"]["done_criteria"] = [{"id": "c1"}]
        out = {"edits": [],
               "noop": [{"id": "c1", "path": "src/absent.py", "line": 1, "excerpt": "x"}]}
        context = {"citation_gaps": {"src/absent.py": "cited but absent at base revision"}}
        with self.assertRaises(ValueError) as caught:
            validate_model_output("implement", out, t, context)
        message = str(caught.exception)
        self.assertIn("src/absent.py", message)
        self.assertIn("base revision", message)
        self.assertNotIn("absent at head", message)

    def test_head_of_degrades_to_empty_outside_version_control(self):
        # head_of's documented fallback: a tree outside version control has no candidate revision to record, so
        # a refused rev-parse degrades to the empty string instead of raising past its caller.
        w = worker()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(w.head_of(Path(tmp)), "")

    def test_head_of_reads_the_tree_head_inside_version_control(self):
        # The other half of the same branch: on a real worktree head_of returns that tree's HEAD, so a fallback
        # that widened to "always empty" would silently disable the implement_head requirement everywhere.
        w = worker()
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            self.assertEqual(w.head_of(tree), self._head(tree))

    def test_a_first_turn_noop_on_a_non_git_tree_advances_on_citations_alone(self):
        # The documented consequence of the '' fallback: with no head a candidate revision cannot exist, so the
        # noop block is judged by its file citations alone and the advance is allowed.
        w, t = worker(), task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src").mkdir()
            (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
            out = {"edits": [],
                   "noop": [{"id": "c1", "path": "src/x.py", "line": 1, "excerpt": "x = 1"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "check-build")
        self.assertEqual(m["impl"]["noop"], out["noop"])
        self.assertIsNone(m["impl"].get("last_correction"))


class ScopeExpansionGuidelineTests(unittest.TestCase):
    """Touchpoint/protected-test scope is a guideline with an explicit documented exception."""

    def _tree(self, tmp):
        tree = Path(tmp)
        (tree / "src").mkdir()
        (tree / "tests").mkdir()
        (tree / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
        (tree / "tests" / "test_x.py").write_text("old\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "base"]):
            subprocess.run(["git", *args], cwd=str(tree), check=True, capture_output=True)
        return tree

    def _task(self, step):
        t = task(step)
        t.update(title="Scope expansion", description="Needs an existing protected test update")
        t["metadata"]["sofa"]["touchpoints"] = ["src/x.py"]
        return t

    def test_parse_scope_expansion_accepts_entries_and_explicit_not_needed(self):
        from sofa.implement import parse_scope_expansion
        self.assertEqual(parse_scope_expansion({"scope_expansion": "not needed"}), [])
        self.assertEqual(parse_scope_expansion({}), [])
        self.assertEqual(parse_scope_expansion({"scope_expansion": [
            {"path": "tests/test_x.py:4", "reason": "the expectation changed"}]}),
            [{"path": "tests/test_x.py", "reason": "the expectation changed"}])
        with self.assertRaises(ValueError):
            parse_scope_expansion({"scope_expansion": [{"path": "tests/test_x.py"}]})
        with self.assertRaises(ValueError):
            parse_scope_expansion({"scope_expansion": [{"path": "../x.py", "reason": "unsafe"}]})

    def test_implement_scope_expansion_records_path_on_task_and_commit(self):
        w, t = worker(), self._task("implement")
        w.log = lambda *a, **k: None
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            out = {"edits": [{"path": "tests/test_x.py", "old": "old", "new": "new"}],
                   "scope_expansion": [{"path": "tests/test_x.py", "reason": "old expectation is now wrong"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "check-build")
            self.assertEqual((tree / "tests" / "test_x.py").read_text(encoding="utf-8"), "new\n")
            self.assertIn("tests/test_x.py", m["touchpoints"])
            self.assertEqual(m["impl"]["scope_expansions"][0]["reason"], "old expectation is now wrong")
            body = subprocess.run(["git", "-C", str(tree), "log", "-1", "--format=%B"],
                                  capture_output=True, text=True, check=True).stdout
            self.assertIn("Documented scope expansions:", body)
            self.assertIn("old expectation is now wrong", body)

    def test_correction_after_publish_adds_a_commit_instead_of_amending_the_pr_head(self):
        w, t = worker(), self._task("implement")
        w.log = lambda *a, **k: None
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            first = {"edits": [{"path": "src/x.py", "old": "x = 1", "new": "x = 2"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", first, tree), "check-build")
            old_head = m["impl"]["implement_head"]
            count = subprocess.run(["git", "-C", str(tree), "rev-list", "--count", "HEAD"],
                                   capture_output=True, text=True, check=True).stdout.strip()
            # Once that commit is the published PR head, a correction must be a fast-forward child commit.
            m["impl"]["pull_request"] = {"head": old_head, "opened": True, "number": 9}
            second = {"edits": [{"path": "src/x.py", "old": "x = 2", "new": "x = 3"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", second, tree), "check-build")
            new_head = m["impl"]["implement_head"]
            self.assertNotEqual(new_head, old_head)
            parent = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD~1"],
                                    capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(parent, old_head)
            new_count = subprocess.run(["git", "-C", str(tree), "rev-list", "--count", "HEAD"],
                                       capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(int(new_count), int(count) + 1)

    def test_implement_edit_outside_touchpoints_without_expansion_stays_refused(self):
        w, t = worker(), self._task("implement")
        w.log = lambda *a, **k: None
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            out = {"edits": [{"path": "tests/test_x.py", "old": "old", "new": "new"}]}
            self.assertEqual(w.apply_model_step(t, m, "implement", out, tree), "protect-tests")
            self.assertIn("protected", m["impl"]["last_correction"])
            self.assertIn("outside this task's permitted files", m["impl"]["last_correction"])
            self.assertEqual((tree / "tests" / "test_x.py").read_text(encoding="utf-8"), "old\n")

    def test_protect_tests_existing_test_needs_scope_expansion_then_accepts_it(self):
        w, t = worker(), self._task("protect-tests")
        w.log = lambda *a, **k: None
        w.run_checks = lambda tree: {"passed": True, "checks": []}
        w.test_inventory = lambda tree: []
        w.test_inventory_revision = lambda tree: "rev"
        m = t["metadata"]["sofa"]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            edit = [{"path": "tests/test_x.py", "old": "old", "new": "changed"}]
            out = {"verdict": "protected", "guards": [], "edits": edit}
            self.assertEqual(w.apply_model_step(t, m, "protect-tests", out, tree), "protect-tests")
            self.assertIn("requires a scope_expansion", m["impl"]["last_correction"])
            self.assertEqual((tree / "tests" / "test_x.py").read_text(encoding="utf-8"), "old\n")
            m["impl"].pop("last_correction", None)
            marked = dict(out, scope_expansion=[{"path": "tests/test_x.py",
                                                 "reason": "the guarded expectation changed"}])
            self.assertEqual(w.apply_model_step(t, m, "protect-tests", marked, tree), "implement")
            self.assertEqual((tree / "tests" / "test_x.py").read_text(encoding="utf-8"), "changed\n")
            self.assertIn("tests/test_x.py", m["touchpoints"])
            self.assertEqual(m["impl"]["scope_expansions"][0]["step"], "protect-tests")

    def test_optional_edits_can_be_omitted_when_acknowledgement_is_present(self):
        w, t = worker(), self._task("implement")
        m = t["metadata"]["sofa"]
        m["done_criteria"] = [{"id": "c1"}]
        with tempfile.TemporaryDirectory() as tmp:
            tree = self._tree(tmp)
            out = {"criteria": [{"id": "c1", "evidence": "src/x.py:1 already satisfies it"}]}
            self.assertIsNone(validate_model_output("implement", out, t, {}))
            normalized = result('{"criteria": [{"id": "c1", "evidence": "src/x.py:1 already satisfies it"}]}',
                                {"step": "implement", "delivery": True})
            self.assertIsNone(validate_model_output("implement", normalized, t, {}))
            self.assertEqual(w.apply_model_step(t, m, "implement", normalized, tree), "check-build")
            self.assertEqual(m["impl"]["acknowledgement"]["criteria"], out["criteria"])

    def test_explicit_not_needed_edits_are_normalized(self):
        out = result('{"edits": "not needed", "noop": [{"id": "c1", "path": "src/x.py", '
                     '"line": 1, "excerpt": "x = 1"}]}', {"step": "implement", "delivery": True})
        self.assertEqual(out["edits"], [])

    def test_commit_edits_protection_accepts_existing_test_only_when_expanded(self):
        from sofa.delivery import commit_edits
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "test").mkdir()
            (tree / "test" / "unit.cpp").write_text("old\n", encoding="utf-8")
            for args in (["init", "-q"], ["add", "-A"],
                         ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "base"]):
                subprocess.run(["git", *args], cwd=str(tree), check=True, capture_output=True)
            head = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], check=True,
                                  capture_output=True, text=True).stdout.strip()
            edit = [{"path": "test/unit.cpp", "old": "old", "new": "new"}]
            with self.assertRaises(Refused):
                commit_edits(tree, head, edit, (), guards=True)
            new_head = commit_edits(tree, head, edit, (), guards=True, expanded=("test/unit.cpp",))
            self.assertNotEqual(new_head, head)


if __name__ == "__main__":
    unittest.main()
