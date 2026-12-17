"""Regression guards for threading the read-only revision tree through runner validation.

Contract under guard (sofa-679a13a6f55b60f38ea987ba0748c82d): validate_step keeps an
optional ``tree=None`` keyword so every existing caller stays green, forwards that
tree to planning.checked_output, and still surfaces a planning refusal as ValueError
so the corrective loop re-asks it. The tree is the read-only snapshot source opened
in runner.dispatch, and it must reach the citation resolution checked_output runs, so
an answer citing a path absent at the base revision is refused instead of passing
silently (criterion C10).
"""

import json
import unittest
from unittest.mock import patch

from diwan import Refused

from sofa.runner import FIELDS, validate_step


PIN = {"step": "define-done", "policy": {"ranks": {}}}
ITEM = {"id": "sofa-fixture", "metadata": {"sofa": {}}}
BUNDLE = {"step": "define-done"}
CONTEXT = {}
# A define-done answer that already passes result()'s own shape check: validate_report
# demands complete retrospective and hand-over blocks before the tree wiring runs.
RETRO = {**dict.fromkeys(FIELDS["retrospective"], "none"), "cheaper": "unsure"}
HANDOVER = {**dict.fromkeys(FIELDS["handover"], "none")}
ANSWER = {"design": "Serve the existing read paths", "criteria": [],
          "retrospective": RETRO, "handover": HANDOVER}
TEXT = json.dumps(ANSWER)


class TreeWiringGuard(unittest.TestCase):
    def test_validate_step_callers_without_a_tree_stay_green(self):
        # C8 sensor: tree stays optional with a None default, so a caller passing the
        # five original arguments positionally keeps working. Fails if the kwarg is
        # added without its default and every existing caller raises TypeError.
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}):
            out = validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT)
        self.assertEqual(out, {"design": "ok"})

    def test_validate_step_still_surfaces_the_planning_refusal_as_valueerror(self):
        # C9 sensor: the tree threading must not move the contract check off the
        # ValueError path; the corrective loop re-asks only a ValueError refusal.
        with patch("sofa.planning.checked_output",
                   side_effect=Refused("missing text: design")) as checked:
            with self.assertRaisesRegex(ValueError, "missing text: design"):
                validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT)
        self.assertEqual(checked.call_args.args, (PIN, ITEM, ANSWER, CONTEXT))

    def test_validate_step_forwards_the_tree_to_checked_output(self):
        # C10 sensor: the snapshot tree reaches checked_output, so the citations in a
        # planning answer are resolved against the base revision instead of being
        # silently skipped. Fails while validate_step drops the tree (4-arg call)
        # back at src/sofa/runner.py:374, the wiring before the tree was threaded.
        tree = "/source"
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}) as checked:
            out = validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT, tree=tree)
        self.assertEqual(out, {"design": "ok"})
        self.assertEqual(checked.call_args.args, (PIN, ITEM, ANSWER, CONTEXT))
        self.assertEqual(checked.call_args.kwargs.get("tree"), tree)

    def test_validate_step_falls_back_when_the_callee_takes_no_tree_keyword(self):
        # C10 sensor, fallback branch (finding 95dafb01): a callee that declares neither a
        # tree keyword nor **kwargs must still receive exactly the four positional
        # arguments, so mounting a snapshot never TypeErrors a research planning step.
        # Every other double in this file accepts the keyword, so the forwarding branch is
        # the only one those cases measure; this case is its mirror. Fails when
        # _tree_checked_output (src/sofa/runner.py) always forwards tree=.
        seen = []

        def four_named(pin, item, value, context):
            seen.append((pin, item, value, context))
            return {"design": "ok"}

        with patch("sofa.planning.checked_output", four_named):
            out = validate_step(PIN, ITEM, BUNDLE, CONTEXT, TEXT, tree="/source")
        self.assertEqual(out, {"design": "ok"})
        self.assertEqual(seen, [(PIN, ITEM, ANSWER, CONTEXT)])


class DispatchTreeGuard(unittest.TestCase):
    """protect-tests extension for sofa-679a13a6f55b60f38ea987ba0748c82d (C10).

    The TreeWiringGuard cases above pin the wiring inside validate_step only. Review
    findings d0f229cd (closure-tree-hop-unpinned), 62c5219f (dispatch-final-checked-output-
    tree-forwarding-unguarded) and e3b3c310 (dispatch-tree-wiring-unpinned) showed the
    dispatch side of the same contract ran with no failing guard: a dispatch-side edit that
    drops the mounted tree keeps every validate_step-level case green. Both cases here
    drive the real runner.dispatch over a read-only snapshot and assert the mounted tree
    reaches planning.checked_output on each hop: the corrective-loop validate closure
    (test_dispatch_validates_the_answer_against_the_mounted_tree) and the final in-block
    resolution (test_dispatch_resolves_the_final_output_against_the_mounted_tree). The
    fixture replaces the gateway bridge with a stub that meters one settled request, yields
    one charged turn and calls the runner's own validate closure from inside the snapshot,
    so no provider turn is served and diwan's classification-research tool contract never
    refuses the turn with HTTP 400 before any runner validate logic runs.
    test_an_unsettled_turn_is_refused_before_the_answer_is_parsed pins the unmetered-turn
    refusal ahead of result()/checked_output inside the same route block.
    """

    def dispatch_once(self, charged=True, text=TEXT):
        import hashlib
        import os
        import subprocess
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock

        import sofa.research
        from diwan import Ledger
        from sofa.runner import dispatch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, state = root / "repo", root / "state"
            repo.mkdir()
            state.mkdir()

            def git(*args):
                return subprocess.run(["git", *args], cwd=repo, check=True,
                                      capture_output=True, text=True).stdout.strip()

            git("init")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Fixture")
            git("config", "commit.gpgsign", "false")
            (repo / "README.md").write_text("main\n")
            git("add", "README.md")
            git("commit", "-m", "fixture")
            revision = git("rev-parse", "HEAD")

            description = "Thread the read-only snapshot through runner validation."
            meta = {"schema_version": 1, "next_step": "define-done",
                    "source": {"path": "internal", "revision": revision,
                               "entry_sha256": hashlib.sha256(description.encode()).hexdigest()}}
            item = {"id": "sofa-dispatch-tree", "title": "Pass the revision tree through",
                    "description": description, "priority": 2, "status": "in_progress",
                    "assignee": "fixture-actor", "labels": ["sofa:q-internal-defects"],
                    "metadata": {"sofa": meta}}
            store = Mock()
            store.issue.side_effect = lambda iid: item
            store.memory_keys.return_value = []
            route = {"provider": "strata", "model": "local", "version": "fixture", "options": {},
                     "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 100}
            bundle = {"queue": "internal-defects", "step": "define-done",
                      "process": "internal-defect", "next": "plan-tasks", "version": "fixture",
                      "skill": "define-done", "skill_version": "v1", "tokens": 100000,
                      "iterations": 3, "allowance": 2, "source_path": "internal",
                      "source_file": None,
                      "policy": {"ranks": {}, "severity": {}, "owner": "fixture-owner"},
                      "host_limits": {"cpu": 1, "memory_bytes": 1, "min_free_memory_bytes": 0,
                                      "workspace_bytes": 1, "min_free_disk_bytes": 0},
                      "timeout": 60, "routes": [route], "prompt": "fixture prompt"}
            calls = []

            class StubBridge:
                """Stands in for sofa.gateway.bridge: one settled turn, no provider call.

                The hop under guard is the validate closure the runner hands to the bridge, so the
                stub calls that closure once, from inside the mounted snapshot, exactly where the
                real bridge's corrective loop would. Skipping it on an uncharged turn keeps the
                unmetered refusal the runner's own first decision.
                """

                def __init__(self, validate):
                    self.validate = validate
                    self.turn = {"charged": charged}

                def __enter__(self):
                    if charged:
                        self.validate(text)
                    return "http://fixture.invalid/v1", self.turn

                def __exit__(self, *exc):
                    return False

            def stub_bridge(ledger_arg, run, route_arg, *args, **kwargs):
                if charged:
                    # Meter one settled request, as the real bridge does, so completion is judged
                    # against charged usage instead of an empty run.
                    request = ledger_arg.begin_request(run, route_arg, 10, 5)
                    ledger_arg.settle(request, "fixture-receipt", route_arg, 10, 5)
                return StubBridge(kwargs["validate"])

            def checked(pin, item_arg, value, context, **kwargs):
                tree = kwargs.get("tree")
                calls.append(tree)
                if tree is not None:
                    # Mount window: the snapshot must still exist while the answer is
                    # resolved, so relocating the check after the with-exit cannot pass.
                    self.assertTrue(os.path.isdir(str(tree)),
                                    "checked_output ran without the snapshot mounted: %r" % (tree,))
                return dict(ANSWER)

            real_snapshot = sofa.research.snapshot
            mounted = {}

            def recording_snapshot(tree_arg, base, refs, checkout_arg):
                inner = real_snapshot(tree_arg, base, refs, checkout_arg)

                class Recording:
                    def __enter__(self):
                        mounted["path"] = inner.__enter__()
                        return mounted["path"]

                    def __exit__(self, *exc):
                        return inner.__exit__(*exc)

                return Recording()

            ledger = Ledger.create(root / "ledger.sqlite", 1, 1)
            self.addCleanup(ledger.close)

            def transport(**kwargs):
                return text

            with patch("sofa.planning.checked_output", side_effect=checked), \
                    patch("sofa.planning.step_context", return_value={}), \
                    patch("sofa.runner.planning_input", return_value="fixture planning input"), \
                    patch("sofa.research.snapshot", recording_snapshot), \
                    patch("sofa.runner.bridge", stub_bridge):
                dispatch(ledger, store, Mock(), Mock(), bundle, routes=[route], output_cap=None,
                         checkout=repo, state=state, transport=transport,
                         owned=("sofa-dispatch-tree", "fixture-actor"), research=True)
            return mounted["path"], calls

    def test_dispatch_validates_the_answer_against_the_mounted_tree(self):
        # C10 sensor, dispatch closure hop (finding d0f229cd): the corrective-loop validate
        # closure must forward the mounted snapshot to validate_step, which forwards it to
        # checked_output. Fails when the closure body drops back to the four-argument call.
        mounted, calls = self.dispatch_once()
        self.assertTrue(mounted)
        self.assertEqual(calls[0], mounted)

    def test_dispatch_resolves_the_final_output_against_the_mounted_tree(self):
        # C10 sensor, final-resolution hop (findings 62c5219f, e3b3c310): the explicit
        # in-block checked_output call must receive tree=answer_tree while the snapshot is
        # still mounted. Fails when that call drops the tree kwarg or leaves the with-block.
        mounted, calls = self.dispatch_once()
        self.assertTrue(mounted)
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(calls[-1], mounted)

    def test_an_unsettled_turn_is_refused_before_the_answer_is_parsed(self):
        # Precedence guard (findings 0887b650, 0936ab60, 4940ac1e, 4a4b97b4, 8aa29e24, c39da2fa,
        # c83bd567, 35297cbc): an unmetered turn carrying an off-contract reply must be refused by
        # its own refusal, never by the parse or contract error. Fails when the charged check
        # moves below result()/checked_output inside the same route block.
        with self.assertRaisesRegex(Refused, "assistant output without a settled request"):
            self.dispatch_once(charged=False, text="{not an answer")


if __name__ == "__main__":
    unittest.main()
