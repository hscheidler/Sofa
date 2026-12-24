"""Regression guards for threading the read-only revision tree through runner validation.

Contract under guard (sofa-679a13a6f55b60f38ea987ba0748c82d): validate_step keeps an
optional ``tree=None`` keyword so every existing caller stays green, forwards that
tree to planning.checked_output, and still surfaces a planning refusal as ValueError
so the corrective loop re-asks it. The tree is the read-only snapshot source opened
in runner.dispatch, and it must reach the citation resolution checked_output runs, so
an answer citing a path absent at the base revision is refused instead of passing
silently (criterion C10).
"""

import copy
import importlib
import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from diwan import Refused

from sofa.runner import FIELDS, validate_step


# Read-only fixture templates. payloads() deep-copies them for every call: the wiring
# cases patch, mutate and compare these objects, so a shared module-level dict would let
# one case's edit reach the next. No test body names a template directly.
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


def payloads():
    """Fresh copies of every fixture payload, one set per call.

    Object identities differ per call (ANSWER, PIN, ITEM, BUNDLE, CONTEXT, RETRO,
    HANDOVER, TEXT), so a case that mutates its payload cannot change another case's,
    and the text is serialized from this call's answer, never a shared constant.
    """
    pin, item, bundle, context, answer = copy.deepcopy((PIN, ITEM, BUNDLE, CONTEXT, ANSWER))
    return SimpleNamespace(PIN=pin, ITEM=item, BUNDLE=bundle, CONTEXT=context,
                           RETRO=answer["retrospective"], HANDOVER=answer["handover"],
                           ANSWER=answer, TEXT=json.dumps(answer))


def require_dispatch_prerequisites():
    """Skip the dispatch cases, by name, when real git or sqlite3 is missing.

    The dispatch fixture drives a real repository and a real SQLite Ledger, so a host
    without either must report a skip naming git/sqlite instead of an ERROR raised by a
    bare CalledProcessError or sqlite3.OperationalError from the fixture body.
    """
    try:
        subprocess.run(["git", "--version"], check=True, capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise unittest.SkipTest("dispatch fixture needs a working git: %s" % (exc,)) from None
    try:
        importlib.import_module("sqlite3")
    except ImportError as exc:
        raise unittest.SkipTest("dispatch fixture needs sqlite3: %s" % (exc,)) from None


class TreeWiringGuard(unittest.TestCase):
    def setUp(self):
        payload = payloads()
        self.pin, self.item = payload.PIN, payload.ITEM
        self.bundle, self.context = payload.BUNDLE, payload.CONTEXT
        self.answer, self.text = payload.ANSWER, payload.TEXT

    def test_validate_step_callers_without_a_tree_stay_green(self):
        # C8 sensor: tree stays optional with a None default, so a caller passing the
        # five original arguments positionally keeps working. Fails if the kwarg is
        # added without its default and every existing caller raises TypeError.
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}):
            out = validate_step(self.pin, self.item, self.bundle, self.context, self.text)
        self.assertEqual(out, {"design": "ok"})

    def test_validate_step_still_surfaces_the_planning_refusal_as_valueerror(self):
        # C9 sensor: the tree threading must not move the contract check off the
        # ValueError path; the corrective loop re-asks only a ValueError refusal.
        with patch("sofa.planning.checked_output",
                   side_effect=Refused("missing text: design")) as checked:
            with self.assertRaisesRegex(ValueError, "missing text: design"):
                validate_step(self.pin, self.item, self.bundle, self.context, self.text)
        self.assertEqual(checked.call_args.args, (self.pin, self.item, self.answer, self.context))

    def test_validate_step_forwards_the_tree_to_checked_output(self):
        # C10 sensor: the snapshot tree reaches checked_output, so the citations in a
        # planning answer are resolved against the base revision instead of being
        # silently skipped. Fails while validate_step drops the tree (4-arg call)
        # back at src/sofa/runner.py:374, the wiring before the tree was threaded.
        tree = "/source"
        with patch("sofa.planning.checked_output", return_value={"design": "ok"}) as checked:
            out = validate_step(self.pin, self.item, self.bundle, self.context, self.text, tree=tree)
        self.assertEqual(out, {"design": "ok"})
        self.assertEqual(checked.call_args.args, (self.pin, self.item, self.answer, self.context))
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
            out = validate_step(self.pin, self.item, self.bundle, self.context, self.text, tree="/source")
        self.assertEqual(out, {"design": "ok"})
        self.assertEqual(seen, [(self.pin, self.item, self.answer, self.context)])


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
    refusal ahead of result()/checked_output inside the same route block. A host without
    real git or sqlite3 skips these cases by name instead of failing inside the fixture.
    """

    def setUp(self):
        # Fresh payload per case: the answer text comes from the builder, never a module
        # constant a sibling case could have mutated.
        self.payload = payloads()

    def bootstrap(self, root):
        """The real dispatch fixture: a git repository at a revision and a SQLite Ledger.

        The cases exist to catch a dropped tree hop in the real coordinator, so the
        fixture keeps real git and a real Ledger rather than doubles; only a host
        without either skips, and the skip names the missing tool instead of an ERROR
        from a CalledProcessError or sqlite3.OperationalError raised in the body.
        """
        require_dispatch_prerequisites()
        import sqlite3
        from pathlib import Path

        from diwan import Ledger

        repo, state = Path(root) / "repo", Path(root) / "state"
        repo.mkdir()
        state.mkdir()

        def git(*args):
            return subprocess.run(["git", *args], cwd=repo, check=True,
                                  capture_output=True, text=True).stdout.strip()

        (repo / "README.md").write_text("main\n")
        try:
            # A real repository: the runner cuts its sparse worktree from this revision.
            git("init")
            # Identity and signing off: the fixture commit must not read a global config.
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Fixture")
            git("config", "commit.gpgsign", "false")
            git("add", "README.md")
            git("commit", "-m", "fixture")
            revision = git("rev-parse", "HEAD")
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest("dispatch fixture needs a working git: %s" % (exc,)) from None
        try:
            # 1 and 1 are the ledger's per-run token and cost cap; the stub's one settled
            # request has to fit under both, so the fixture meters nothing else.
            ledger = Ledger.create(root / "ledger.sqlite", 1, 1)
        except sqlite3.Error as exc:
            raise unittest.SkipTest("dispatch fixture needs sqlite3: %s" % (exc,)) from None
        except OSError as exc:
            # A ledger path the host refuses is a fixture prerequisite too; name ledger, never git.
            raise unittest.SkipTest("dispatch fixture needs a writable ledger: %s" % (exc,)) from None
        self.addCleanup(ledger.close)
        return repo, state, revision, ledger

    def dispatch_once(self, charged=True, text=None):
        import hashlib
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock

        import sofa.research
        from sofa.runner import dispatch

        payload = self.payload
        text = payload.TEXT if text is None else text
        answer = payload.ANSWER

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, state, revision, ledger = self.bootstrap(root)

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
            # Zero-priced local route: only a zero-cost route may delegate response length
            # to OpenCode, and 100 output tokens keeps the fixture's single turn short.
            route = {"provider": "strata", "model": "local", "version": "fixture", "options": {},
                     "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 100}
            # Bootstrap metering: one gross step reserve, three corrective iterations and
            # two correction rounds, the same triple bundle_for_step gives every step.
            bundle = {"queue": "internal-defects", "step": "define-done",
                      "process": "internal-defect", "next": "plan-tasks", "version": "fixture",
                      "skill": "define-done", "skill_version": "v1", "tokens": 100000,
                      "iterations": 3, "allowance": 2, "source_path": "internal",
                      "source_file": None,
                      "policy": {"ranks": {}, "severity": {}, "owner": "fixture-owner"},
                      # Host capacity probe: 1 cpu and 1 byte floors keep the probe cheap.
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
                    # Meter one settled request as the real bridge does: 10 in / 5 out units
                    # pin the ledger's per-request metering, so completion is judged against
                    # charged usage instead of an empty run.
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
                return dict(answer)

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
