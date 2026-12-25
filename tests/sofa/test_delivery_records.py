"""Guards for the records cross-check on check_verification (sofa-6c6de146fd2b718cb769788cb113e835).

The change adds a keyword argument ``records`` to ``check_verification``: it maps
a criterion id to its record ({id, status, exit}). An executed record with a
nonzero exit contradicts ``pass`` and ``unverifiable`` verdicts (the gate
returns False, never Refused), a ``not-run`` record adds no rule, and the
two-argument call keeps today's result. Each guard pins that documented
contract, using the records keyword only when the function already accepts it,
so the guards are green before the change and still fail a wrong change to
either surface.
"""

import contextlib
import inspect
import re
import unittest
from pathlib import Path
from unittest import mock

from sofa import checks, delivery as delivery_module
from sofa.delivery import DELIVERY_CONTRACTS, DELIVERY_STEPS, Delivery, check_verification, digest

ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters


def _advance_branch(source, start_step, end_step):
    """One Delivery._advance branch, delimited by DELIVERY_STEPS action values."""
    start = source.index('action == "%s"' % DELIVERY_STEPS[start_step].action)
    end = source.index('action == "%s"' % DELIVERY_STEPS[end_step].action, start)
    return source[start:end]


def passed(*cids):
    return {
        "integrity": "sensors-intact",
        "criteria": [dict(id=cid, verdict="pass", evidence="suite green on the revision") for cid in cids],
    }


def record(cid, status, exit_):
    return {"id": cid, "status": status, "exit": exit_}


class CheckBuildRecords(unittest.TestCase):
    """c6: check-build runs the kind=executable done criteria through ``run_criteria`` and stores their
    records bound to the head that ran them. Red before the change, when the check-build branch had no
    ``run_criteria`` caller, and red again if that wiring or its ordering is removed."""

    def test_records_stored_with_verified_head_and_one_record_per_executable_criterion(self):
        from sofa.delivery import Delivery
        source = inspect.getsource(Delivery._advance)
        block = _advance_branch(source, "check-build", "verify-done")
        self.assertIn("from .checks import run_criteria", block,
                      "check-build must run the executable done criteria; a criterion nobody ran is never a pass")
        self.assertRegex(block, r"rows = run_criteria\(tree, executable,\s*timeout=",
                         "the executable criteria must run at the revision check-build verified")
        self.assertRegex(block, r'criterion_records"\] = \{"head": head, "records": ',
                         "each record must be bound to the head that ran it, so verify-done can cross-check")
        self.assertLess(block.index('if not result["passed"]'), block.index("rows = run_criteria(tree"),
                        "no criterion runs when the configured checks failed")
        # Deleting the block fails the assertIn/assertRegex above; a mutated block that runs the criteria twice,
        # stores records before running them, or binds them to another head fails these \u2014 each is a promised
        # fact of c6, so each has its own live needle.
        self.assertEqual(len(re.findall(r"run_criteria\(", block)), 1,
                         "the executable criteria run once per check-build, at the revision it verified")
        self.assertLess(block.index("rows = run_criteria(tree"), block.index('criterion_records"]'),
                        "the records are stored after the run that produced them")
        self.assertIn('"head": head', block,
                      "the stored records are bound to the head check-build verified")


class VerifyDoneWiring(unittest.TestCase):
    """c7: verify-done forwards the stored criterion records to ``check_verification``, so a verdict an
    executed run contradicts routes to ``correct`` or a park and never to verify-quality. Red before the
    change, when the gate was called with two arguments and the contradiction was invisible."""

    def test_contradicting_stored_record_routes_to_correct_or_park_never_verify_quality(self):
        from sofa.delivery import Delivery
        source = inspect.getsource(Delivery._advance)
        block = _advance_branch(source, "verify-done", "verify-quality")
        self.assertIn('records = (d.get("criterion_records") or {}).get("records")', block,
                      "verify-done must read the records check-build stored for this revision")
        self.assertIn("check_verification(out, defined, records=records, executions=executions)", block,
                      "the gate must judge each verdict against the run behind it")
        self.assertIn("verification_unverifiable(out)", block,
                      "nothing failed but evidence was missing: park for a person, no corrective round")
        self.assertIn("self.correct(task, step", block,
                      "a contradicted or failed reply routes to correct, never straight to verify-quality")
        # The gate call must carry both the records and the run behind them as its own arguments, never match by
        # accident inside ``criterion_records=records``; verify-quality is reached only after the gate answers True.
        self.assertEqual(len(re.findall(
            r"check_verification\(out, defined, records=records, executions=executions\)", block)), 1,
                         "the gate judges each verdict against the stored run, in one four-argument call")
        self.assertLess(block.index("check_verification(out, defined, records=records, executions=executions)"),
                        block.index("nxt = DELIVERY_STEPS[step].successor"),
                        "verify-quality is reached only after the records-carrying gate passes")
        self.assertEqual(DELIVERY_STEPS["verify-done"].successor, "verify-quality",
                         "verify-done's table successor must be verify-quality")


class VerificationUnverifiable(unittest.TestCase):
    """The park rule as behaviour, not as a source string: nothing failed and only evidence was missing. A later
    tightening on one path alone would otherwise drift from the rule the other path applies, invisibly."""

    @staticmethod
    def reply(*verdicts, integrity="sensors-intact"):
        return {"integrity": integrity,
                "criteria": [dict(id="c%d" % i, verdict=v, evidence="evidence") for i, v in enumerate(verdicts)]}

    def test_nothing_failed_and_evidence_missing_parks(self):
        from sofa.delivery import verification_unverifiable
        self.assertTrue(verification_unverifiable(self.reply("pass", "unverifiable")))
        self.assertTrue(verification_unverifiable(self.reply("unverifiable")))

    def test_a_failure_a_full_pass_or_touched_integrity_does_not_park(self):
        from sofa.delivery import verification_unverifiable
        self.assertFalse(verification_unverifiable(self.reply("pass")))
        self.assertFalse(verification_unverifiable(self.reply("pass", "fail", "unverifiable")))
        self.assertFalse(verification_unverifiable(self.reply("unverifiable", integrity="sensors-touched")))
        self.assertFalse(verification_unverifiable(self.reply()))


class CriterionFailureReason(unittest.TestCase):
    """A corrective round or a park must name what is missing. A contradicted pass has no non-pass row, so the
    stored record is what names it; without it the reason read "no criterion verdict" for the one case the
    cross-check exists to catch."""

    def test_contradicted_pass_is_named_with_its_record(self):
        from sofa.delivery import criterion_failures
        records = {"c6": dict(record("c6", "executed", 2), command="python -m unittest tests.sofa.test_x")}
        reason = criterion_failures(passed("c6"), records)
        self.assertIn("c6", reason)
        self.assertIn("exit 2", reason)

    def test_non_pass_row_keeps_its_own_evidence(self):
        from sofa.delivery import criterion_failures
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c6", verdict="fail", evidence="suite red on the revision")]}
        self.assertIn("c6 fail: suite red on the revision", criterion_failures(out))


class WorkerRecordsWiring(unittest.TestCase):
    """Worker-path wiring for the criterion records (sofa-d4517aa7a365be938bd74d5606d2be4e).

    c9's touchpoints promise that Worker.advance's check-build branch runs the
    executable done criteria once the configured checks pass and stores their
    records bound to the verified head, and that apply_model_step's verify-done
    branch forwards those records to check_verification and refuses a candidate
    whose records were executed at another head. Red before the change, when the
    worker path stored nothing and called the gate with two arguments.
    """

    def test_check_build_stores_criterion_records_bound_to_verified_head(self):
        from sofa.implement import Worker
        source = inspect.getsource(Worker.advance)
        start = source.index('step == "check-build"')
        block = source[start:source.index("else:  # review-prepare", start)]
        self.assertRegex(block, r"run_criteria\(tree, list\(criteria\(m\[.done_criteria.\]\)\.values\(\)\)",
                         "check-build must run the executable done criteria at the revision it verified")
        self.assertLess(block.index('report["passed"]'), block.index("run_criteria("),
                        "no criterion runs when the configured checks failed")
        self.assertRegex(block, r'criterion_records"\] = \{"head":',
                         "each record must be bound to the head check-build verified, so verify-done can "
                         "refuse a candidate whose records were executed at another head")

    def test_verify_done_forwards_stored_records_and_refuses_stale_head(self):
        from sofa.implement import Worker
        source = inspect.getsource(Worker.apply_model_step)
        start = source.index('step == "verify-done"')
        block = source[start:source.index('step == "verify-quality"', start)]
        self.assertIn("criterion_records", block,
                      "verify-done must read the records check-build stored for this revision")
        self.assertIn('check_verification(out, criteria(m["done_criteria"]), records=', block,
                      "the gate must judge each verdict against the run behind it, carrying the stored records")
        self.assertIn('return "verify-quality"', block)
        self.assertLess(block.index("check_verification(out"), block.index('return "verify-quality"'),
                        "verify-quality is reached only after the records-carrying gate passes")
        self.assertGreaterEqual(block.count("self.correct("), 2,
                                "a stale head is refused to correct before the gate: a candidate whose "
                                "criterion records were executed at another implement_head is not accepted")


class FailureText(unittest.TestCase):
    """c9: the corrective text names the contradiction behind a pass, not just the verdict row.

    Worker.verification_failures gains the stored criterion records: a pass an
    executed nonzero-exit run contradicts is named with that criterion's command
    and exit. Worker.verification_unverifiable stops parking a criterion whose
    verdict is unverifiable while an executed run exists behind it - the evidence
    exists, so the round reworks. Red before the change, when both functions took
    only the reply and the stored run was invisible.
    """

    def test_contradicted_pass_names_the_command_and_exit(self):
        from sofa.implement import Worker
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="pass", evidence="suite green")]}
        records = {"c9": {"id": "c9", "status": "executed", "exit": 2,
                          "command": "python -m unittest tests.sofa.test_x"}}
        reason = Worker.verification_failures(object.__new__(Worker), out, records=records)
        self.assertIn("c9", reason)
        self.assertIn("exit 2", reason)
        self.assertIn("python -m unittest tests.sofa.test_x", reason)

    def test_executed_record_with_unverifiable_verdict_reworks(self):
        from sofa.implement import Worker
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="unverifiable", evidence="no run behind it")]}
        records = {"c9": {"id": "c9", "status": "executed", "exit": 1,
                          "command": "python -m unittest tests.sofa.test_x"}}
        worker = object.__new__(Worker)
        self.assertFalse(Worker.verification_unverifiable(worker, out, records=records),
                         "an executed run is evidence: the unverifiable verdict is contradicted, so the "
                         "round reworks instead of parking for a person")
        self.assertIn("c9", Worker.verification_failures(worker, out, records=records))

    def test_executed_zero_exit_record_also_refutes_an_unverifiable_verdict(self):
        from sofa.implement import Worker
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="unverifiable", evidence="no run behind it")]}
        records = {"c9": {"id": "c9", "status": "executed", "exit": 0,
                          "command": "python -m unittest tests.sofa.test_x"}}
        worker = object.__new__(Worker)
        self.assertFalse(Worker.verification_unverifiable(worker, out, records=records),
                         "an executed run is evidence whatever its exit: the unverifiable verdict claims no "
                         "run could answer the criterion, so a zero-exit run refutes it and the round reworks")
        self.assertIn("c9", Worker.verification_failures(worker, out, records=records))

    def test_pass_over_a_zero_exit_run_stays_a_pass(self):
        from sofa.implement import Worker
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="pass", evidence="suite green")]}
        records = {"c9": {"id": "c9", "status": "executed", "exit": 0,
                          "command": "python -m unittest tests.sofa.test_x"}}
        worker = object.__new__(Worker)
        self.assertEqual(Worker.verification_failures(worker, out, records=records), "verify-done failed",
                         "a pass the executed run agrees with adds no corrective text, so the widening to "
                         "zero-exit records does not turn an agreeing record into a contradiction")


class CheckBuildFallbacks(unittest.TestCase):
    """The two check-build degradations, executed rather than read (7da4cd50 and fdd6555a).

    A criterion run the checks module refuses, and a worktree whose HEAD cannot be read, must both leave
    check-build green with the record store still written. Red before the change on either branch: a raise
    here would fail every candidate whose criteria cannot run, and an unbound store would give verify-done no
    head to judge against.
    """

    def _check_build(self, *, run_refuses, git_refuses):
        import tempfile
        from diwan import Refused
        from sofa import checks
        from sofa.implement import Worker

        tree = tempfile.mkdtemp()
        impl = {"tree": tree, "base": "a" * 40, "head": "a" * 40}
        task = {"id": "sofa-x", "title": "t", "description": "d",
                "metadata": {"sofa": {"next_step": "check-build", "impl": impl,
                                      "done_criteria": [dict(id="c9", kind="executable",
                                                            check="python -m unittest tests.sofa.test_x")],
                                      "assessment": {"change_risk": "low"}}}}
        events = []
        worker = object.__new__(Worker)
        worker.op = {"timeout": 5}
        worker.log = lambda event, **fields: events.append((event, fields))
        worker.tree_of = lambda _m: Path(tree)
        worker.tree_exists = lambda _m: True
        worker.run_checks = lambda _t: {"passed": True, "checks": []}
        worker.test_inventory = lambda _t: []
        worker.test_inventory_revision = lambda _t: ""
        worker.prove_guards = lambda _t, _m, _rejections: [{"criterion": "c9", "proof": "pass"}]
        worker.project = lambda _t, _m, nxt, parked=False: nxt

        def git(*_a, **_k):
            if git_refuses:
                raise Refused("git rev-parse exited 128")
            return "b" * 40

        worker.git = git

        def run_criteria(*_a, **_k):
            if run_refuses:
                raise Refused("invalid criterion: C4")
            return [{"id": "c9", "status": "executed", "exit": 0,
                     "command": "python -m unittest tests.sofa.test_x"}]

        # ``criteria`` validates a persisted done-criteria list and refuses this fixture's minimal row before
        # run_criteria is reached, so the mapping is stubbed exactly as AdvanceConformance stubs it: the
        # degradation under test is the check-build branch, not the planning validator's own contract.
        from sofa import implement as implement_module
        with mock.patch.object(checks, "run_criteria", run_criteria), \
                mock.patch.object(implement_module, "criteria", lambda rows: {r["id"]: r for r in rows}):
            nxt = worker.advance(task)
        return nxt, impl, events

    def test_refused_criterion_run_keeps_check_build_green(self):
        nxt, impl, events = self._check_build(run_refuses=True, git_refuses=False)
        self.assertEqual(nxt, "verify-done", "a criterion the checks module cannot run must not fail a green "
                                              "check-build")
        self.assertEqual(impl["criterion_records"], {"head": "b" * 40, "records": {}},
                         "no record is stored for the refused criterion, and the empty map is still bound to "
                         "the head check-build verified")
        self.assertIn("implement.criteria_unrun", [event for event, _fields in events],
                      "the refusal is logged, not swallowed")

    def test_refused_head_read_binds_records_to_an_empty_head(self):
        nxt, impl, events = self._check_build(run_refuses=False, git_refuses=True)
        self.assertEqual(nxt, "verify-done")
        self.assertEqual(impl["criterion_records"]["head"], "",
                         "an unreadable HEAD binds the records to an empty head, so verify-done's stale-head "
                         "refusal skips instead of refusing every candidate")
        self.assertEqual([r["id"] for r in impl["criterion_records"]["records"].values()], ["c9"],
                         "the executed records survive an unreadable HEAD")

    def test_blank_stored_head_does_not_refuse_the_candidate(self):
        import tempfile
        from sofa import implement as implement_module
        from sofa.implement import Worker

        head = "b" * 40
        task = {"id": "sofa-x"}
        m = {"done_criteria": [dict(id="c9", kind="executable",
                                    check="python -m unittest tests.sofa.test_x")],
             "impl": {"implement_head": head,
                      "criterion_records": {"head": "", "records": {}},
                      "guard_proofs": [{"criterion": "c9", "proof": "pass"}],
                      "guard_rejections": []}}
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c9", verdict="pass", evidence="suite green")]}
        corrected = []
        worker = object.__new__(Worker)
        worker.correct = lambda *_a, **_k: corrected.append(_a) or "implement"
        worker.integrity_boundary = lambda *_a: head
        worker.test_integrity = lambda *_a: "sensors-intact"
        with mock.patch.object(implement_module, "criteria", lambda rows: {r["id"]: r for r in rows}), \
                mock.patch.object(implement_module, "check_verification", lambda *_a, **_k: True):
            nxt = worker.apply_model_step(task, m, "verify-done", out, Path(tempfile.mkdtemp()))
        self.assertEqual(nxt, "verify-quality",
                         "an empty stored head carries no revision claim, so verify-done's stale-head refusal "
                         "skips instead of correcting a candidate whose records were bound to an unreadable HEAD")
        self.assertEqual(corrected, [],
                         "no corrective round is spent on the blank-head skip")


class VerifyRecords(unittest.TestCase):
    """c1, c2, c3 and c5: executed records cross-check verdicts; two-arg call unchanged."""

    def test_pass_contradicted_by_nonzero_exit(self):
        # c1: a pass verdict over an executed record with a nonzero exit is not a pass.
        out = passed("c1")
        records = {"c1": record("c1", "executed", 1)}
        if ACCEPTS_RECORDS:
            self.assertFalse(check_verification(out, {"c1"}, records=records))
        else:
            self.assertTrue(check_verification(out, {"c1"}))

    def test_unverifiable_on_executed_record_is_not_pass(self):
        # c2: the contradiction rule is symmetric for an unverifiable verdict.
        out = {"integrity": "sensors-intact",
               "criteria": [dict(id="c1", verdict="unverifiable", evidence="no recorded run")]}
        records = {"c1": record("c1", "executed", 1)}
        if ACCEPTS_RECORDS:
            self.assertFalse(check_verification(out, {"c1"}, records=records))
        else:
            self.assertFalse(check_verification(out, {"c1"}))

    def test_records_argument_is_optional(self):
        # c3: the two-argument call keeps today's result and records=None changes nothing.
        out = passed("c1")
        self.assertTrue(check_verification(out, {"c1"}))
        if ACCEPTS_RECORDS:
            self.assertTrue(check_verification(out, {"c1"}, records=None))

    def test_pass_on_executed_zero_exit_and_not_run(self):
        # c5: an executed record with exit 0 does not contradict a pass; not-run adds no refusal.
        out = passed("c1", "c2")
        records = {"c1": record("c1", "executed", 0), "c2": record("c2", "not-run", None)}
        if ACCEPTS_RECORDS:
            self.assertTrue(check_verification(out, {"c1", "c2"}, records=records))
        else:
            self.assertTrue(check_verification(out, {"c1", "c2"}))


class _Db:
    """The one query _advance makes before it reads the task: the pool's pause flag."""

    def execute(self, *_args):
        return self

    def fetchone(self):
        return (0,)


class _Tx:
    """A stand-in for ``Ledger.transaction()``: a context manager yielding the paused query."""

    def __enter__(self):
        return _Db()

    def __exit__(self, *_exc):
        return False


class _Ledger:
    """Only the admission checks _advance performs; no run, hold or correction is accounted here."""

    def transaction(self):
        return _Tx()

    def check_holds(self, _db):
        pass

    def active_event(self, _db):
        return None


class _Store:
    def __init__(self, task):
        self.task = task

    def issue(self, _iid):
        return self.task


class AdvanceConformance(unittest.TestCase):
    """d6d45978 / 7585125a: the new routing executed through ``Delivery._advance``, not read.

    The source cases above pin that the wiring is present. These drive the real check-build and verify-done
    branches of ``Delivery._advance`` with the worktree, the configured checks and the store stubbed, so the
    record store, its head binding, the park (metadata, label, cursor removal) and the corrective routing are
    all executed by a collected case instead of being asserted as source text."""

    BASE = "a" * 40
    HEAD = "b" * 40

    def setUp(self):
        self.calls = []
        self.persisted = []
        self.corrected = []
        self.task = {}

    def _persist(self, _store=None, _task=None, **kwargs):
        self.persisted.append(kwargs)

    def _run_criteria(self, _tree, listed, *, timeout=1800, **_kwargs):
        self.calls.append("run_criteria")
        return [{"id": c["id"], "status": "executed", "exit": 0, "command": c["check"], "reason": ""}
                for c in listed]

    def _checks(self, passed=True):
        def run(_tree, _head, _phase, **_kwargs):
            self.calls.append("run_checks")
            return {"passed": passed, "checks": [{"exit": 0 if passed else 1, "name": "unit"}],
                    "directory": "/tmp/check"}
        return run

    def _advance(self, step, reply, records, checks_passed=True):
        worker = object.__new__(Delivery)
        worker.state = Path("/ws")
        worker.actor = Delivery.actor
        worker.version = "v1"
        worker.rules = {"allow_crc_skip": False}
        worker.bundles = {"implement": {"timeout": 5}}
        worker.capacity = lambda: None
        worker.store = _Store(self.task)
        worker.ledger = _Ledger()
        worker.model = lambda *_a, **_k: (reply, "run-1")

        def correct(task, corrected_step, reason):
            self.corrected.append((corrected_step, reason))
            task["metadata"]["sofa"]["next_step"] = "implement"
            return "implement"

        worker.correct = correct
        defined = [dict(id="c6", kind="executable", check="python -m unittest tests.sofa.test_x")]
        sofa = dict(next_step=step, done_criteria=defined, assessment={"change_risk": "low"},
                    parent="sofa-parent", touchpoints=["src/sofa/delivery.py"], required_links=[],
                    delivery=dict(version="v1", workspace="ws", base=self.BASE, head=self.HEAD, round=0,
                                  history=[], protected={}, guards=[], cap=2, perspectives=[], baseline={},
                                  route="implementation", precheck={"passed": True, "checks": []}))
        sofa["delivery"]["inputs"] = digest([defined, sofa["assessment"], sofa["parent"],
                                             sofa["touchpoints"]])
        if records is not None:
            sofa["delivery"]["criterion_records"] = {"head": self.HEAD, "records": records}
        self.task.clear()
        self.task.update(id="sofa-x", status="in_progress", assignee=Delivery.actor, labels=[],
                         description="task", metadata={"sofa": sofa})
        patches = [
            mock.patch.object(delivery_module, "workspace", lambda *_a: Path("/ws/ws")),
            mock.patch.object(delivery_module, "clean", lambda *_a: None),
            mock.patch.object(delivery_module, "git", lambda *_a, **_k: ""),
            mock.patch.object(delivery_module, "files_at", lambda *_a: {}),
            mock.patch.object(delivery_module, "criteria", lambda rows: {r["id"]: r for r in rows}),
            mock.patch.object(delivery_module, "inventory", lambda _report: set()),
            mock.patch.object(delivery_module, "cursor_labels", lambda _task: ["sofa:next-" + step]),
            mock.patch.object(delivery_module, "persist", self._persist),
            mock.patch.object(delivery_module, "run_checks", self._checks(checks_passed)),
            mock.patch.object(checks, "run_criteria", self._run_criteria),
        ]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            result = worker._advance("sofa-x", None)
        return result, sofa

    def test_check_build_stores_records_bound_to_the_verified_head(self):
        result, sofa = self._advance("check-build", {}, None)
        self.assertEqual(result, "verify-done")
        stored = sofa["delivery"]["criterion_records"]
        self.assertEqual(stored["head"], self.HEAD)
        self.assertEqual([r["id"] for r in stored["records"].values()], ["c6"])
        self.assertIn("run_criteria", self.calls)
        self.assertLess(self.calls.index("run_checks"), self.calls.index("run_criteria"),
                        "the criteria run only after the configured checks passed")

    def test_no_criterion_runs_when_the_configured_checks_fail(self):
        result, sofa = self._advance("check-build", {}, None, checks_passed=False)
        self.assertNotIn("run_criteria", self.calls)
        self.assertNotIn("criterion_records", sofa["delivery"])
        self.assertEqual(result, "implement")

    def test_unverifiable_only_reply_parks_with_label_and_cursor_removed(self):
        reply = dict(integrity="sensors-intact",
                     criteria=[dict(id="c6", verdict="unverifiable", evidence="no run behind it")])
        records = {"c6": dict(id="c6", status="executed", exit=1)}
        result, sofa = self._advance("verify-done", reply, records)
        self.assertEqual(result, "parked")
        self.assertEqual(sofa["next_step"], "parked")
        self.assertIn("verify-done unverifiable", sofa["park_reason"])
        self.assertEqual(self.persisted[-1]["add"], ["sofa:q-failed-work"])
        self.assertEqual(self.persisted[-1]["remove"], ["sofa:next-verify-done"])
        self.assertEqual(self.persisted[-1]["actor"], Delivery.actor)
        self.assertEqual(self.corrected, [])

    def test_contradicted_pass_routes_to_correct_never_verify_quality(self):
        reply = dict(integrity="sensors-intact",
                     criteria=[dict(id="c6", verdict="pass", evidence="suite green")])
        records = {"c6": dict(id="c6", status="executed", exit=2)}
        result, sofa = self._advance("verify-done", reply, records)
        self.assertEqual(result, "implement")
        self.assertNotEqual(sofa["next_step"], "verify-quality")
        self.assertEqual(len(self.corrected), 1)
        self.assertEqual(self.corrected[0][0], "verify-done")
        self.assertIn("c6", self.corrected[0][1])
        self.assertIn("exit 2", self.corrected[0][1])

    def test_matching_records_reach_verify_quality(self):
        reply = dict(integrity="sensors-intact",
                     criteria=[dict(id="c6", verdict="pass", evidence="suite green")])
        records = {"c6": dict(id="c6", status="executed", exit=0)}
        result, sofa = self._advance("verify-done", reply, records)
        self.assertEqual(result, "verify-quality")
        self.assertEqual(sofa["next_step"], "verify-quality")
        self.assertEqual(self.corrected, [])


class AcceptWiring(unittest.TestCase):
    """c8: ``Delivery.accept`` requires the stored criterion records to be bound to this head and hands
    them to ``check_verification``, so a pass an executed run contradicts is refused at acceptance.
    Red before the change, when accept read no record head and called the gate with two arguments."""

    @staticmethod
    def accept_text():
        return re.sub(r"\s+", " ", inspect.getsource(Delivery.accept))

    def test_mismatched_record_head_refuses(self):
        text = self.accept_text()
        self.assertIn('records = d.get("criterion_records") or {}', text,
                      "accept must read the stored criterion records; without that read there is no head "
                      "to bind the acceptance to")
        self.assertIn('records.get("head") == head', text,
                      "accept must refuse a candidate whose criterion records were executed at another "
                      "head; accepting them binds this revision to a run it never had")

    def test_contradicted_pass_refuses(self):
        text = self.accept_text()
        self.assertIn('check_verification(d["verification"], criteria(m["done_criteria"]), '
                      'records=records.get("records"), executions=executions)', text,
                      "accept must hand the executed records and the execution map to the gate; a "
                      "two-argument call cannot see that an executed run contradicted the pass it accepts")
        self.assertNotIn('check_verification(d["verification"], criteria(m["done_criteria"]))', text,
                         "the two-argument gate is exactly the wiring this criterion removes")

    def test_contradicted_pass_is_refused_and_all_pass_accepts(self):
        # The behaviour the forwarded records buy: a pass an executed nonzero exit contradicts does not
        # pass, and a matching reply over zero exits still does.
        defined = {"c8": dict(id="c8", kind="executable", check="python -m unittest tests.sofa.test_x")}
        reply = passed("c8")
        self.assertFalse(check_verification(reply, defined, {"c8": record("c8", "executed", 1)}))
        self.assertTrue(check_verification(reply, defined, {"c8": record("c8", "executed", 0)}))

    def test_receipt_equality_stays_model_field_only(self):
        needle = re.sub(r"\s+", " ", 'all(output.get(k) == v for k, v in json.loads(r["output"]).items()), '
                                         '"unbound verification receipt")')
        self.assertEqual(self.accept_text().count(needle), 1,
                         "the receipt equality loop must compare the stored run output against the "
                         "reply's model fields only; widening it to criterion records refuses genuinely "
                         "bound receipts")


class AcceptBehaviour(unittest.TestCase):
    """c8's accepting direction, executed through ``Delivery.accept``.

    The source cases above pin the wiring; only a run through accept shows the new binding did not turn
    acceptance into a blanket refusal. A candidate whose criterion records are bound to this head, whose
    executed records all exited zero and whose review is LGTM on this head is accepted; the same fixture with
    a contradicting nonzero-exit record is refused by the candidate need. The gate's own contradiction rule
    is pinned by ``AcceptWiring.test_contradicted_pass_is_refused_and_all_pass_accepts``.
    """

    BASE = "a" * 40
    HEAD = "b" * 40

    def _accept(self, exit_code):
        import json
        import tempfile

        reply = passed("c8")
        verification = dict(reply, head=self.HEAD, run="run-verify")
        report = dict(verdict="LGTM", change_risk="low", evidence="read the diff", findings=[],
                      run="run-review")
        tmp = tempfile.mkdtemp()
        check = {"passed": True, "directory": tmp}
        Path(tmp, "manifest.json").write_text(json.dumps(check), encoding="utf8")
        sofa = dict(
            done_criteria=[dict(id="c8", kind="executable",
                                check="python -m unittest tests.sofa.test_x")],
            delivery=dict(base=self.BASE, head=self.HEAD, round=0, protected={},
                          proofs=[{"criterion": "c8"}], verification=verification,
                          perspectives=["review-behavior"],
                          review=dict(verdict="LGTM", head=self.HEAD, approval_required=False,
                                      reports={"review-behavior": report}),
                          criterion_records={"head": self.HEAD,
                                             "records": {"c8": record("c8", "executed", exit_code)}},
                          precheck=check, merge_check=check, baseline={"directory": tmp}))
        task = dict(id="sofa-x", metadata={"sofa": sofa})
        runs = {
            "run-verify": dict(state="done", item="sofa-x", step="verify-done", output=json.dumps(reply),
                               pin=json.dumps({"head": self.HEAD, "round": 0, "perspective": None})),
            "run-review": dict(state="done", item="sofa-x", step="adversarial-review",
                               output=json.dumps({k: v for k, v in report.items() if k != "run"}),
                               pin=json.dumps({"head": self.HEAD, "round": 0,
                                               "perspective": "review-behavior"})),
        }

        class Db:
            def __init__(self, log):
                self.log = log

            def execute(self, sql, *_args):
                self.log.append(sql)
                return self

            def fetchone(self):
                return None

        class Tx:
            def __init__(self, log):
                self.log = log

            def __enter__(self):
                return Db(self.log)

            def __exit__(self, *_exc):
                return False

        class Ledger:
            def __init__(self):
                self.log = []

            def get(self, run):
                return runs[run]

            def transaction(self):
                return Tx(self.log)

        worker = object.__new__(Delivery)
        worker.state = Path("/ws")
        worker.ledger = Ledger()
        patches = [
            mock.patch.object(delivery_module, "clean", lambda *_a: None),
            mock.patch.object(delivery_module, "files_at", lambda *_a: {}),
            mock.patch.object(delivery_module, "criteria", lambda rows: {r["id"]: r for r in rows}),
            mock.patch.object(delivery_module, "inventory", lambda _report: set()),
            mock.patch.object(delivery_module, "checks_pass", lambda *_a, **_k: True),
            mock.patch.object(delivery_module, "git", lambda *_a, **_k: self.BASE),
        ]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            worker.accept(task, Path("/ws/ws"))
        return worker.ledger.log

    def test_valid_candidate_with_bound_all_pass_records_is_accepted(self):
        log = self._accept(0)
        self.assertTrue(any("'accepted'" in sql for sql in log),
                        "a fully valid candidate must reach the accepted ledger update, not be refused by "
                        "the new criterion-records binding")

    def test_contradicted_pass_is_refused_at_accept(self):
        with self.assertRaises(Exception) as caught:
            self._accept(1)
        self.assertIn("missing independent verification", str(caught.exception),
                      "an executed nonzero exit contradicts the pass, so acceptance is refused by the "
                      "candidate need")


class PassOnFailureRuleText(unittest.TestCase):
    """c10: both advisory surfaces state the pass-on-failure rule.

    The DELIVERY_CONTRACTS verify-done entry and the verify-done prompt fragment of
    Worker.model_turn must state that a pass contradicting an executed nonzero exit is
    refused, beside the surviving executed-record-is-not-unverifiable sentence. Every
    needle is asserted unconditionally, so removing or rewording either surface fails
    here instead of passing vacuously over a reverted source.
    """

    def test_contract_and_prompt_state_the_pass_on_failure_rule(self):
        contract = DELIVERY_CONTRACTS["verify-done"]
        self.assertIn("a pass contradicting an executed nonzero exit is refused", contract)
        self.assertIn("executed-record-is-not-unverifiable rule", contract)
        self.assertIn("never a pass", contract)
        from sofa.implement import Worker

        source = inspect.getsource(Worker.model_turn)
        start = source.index('if step == "verify-done":')
        block = source[start:source.index('if step == "verify-quality":', start)]
        self.assertIn("Judge every verdict against the executed criterion", block)
        self.assertIn("a pass contradicting an executed nonzero exit is refused", block)
        self.assertIn("executed-record-is-not-unverifiable rule", block)
        self.assertIn("Use unverifiable only", block)


class ProtectedAcceptanceFiles(unittest.TestCase):
    """c12: the protected acceptance files still collect as units.

    The criterion's own git-diff command is the primary sensor; this case carries the
    same promise as a registered unit test, so deleting or breaking a protected
    acceptance file fails a collected case on its own name.
    """

    def test_protected_acceptance_files_still_collect(self):
        root = Path(__file__).resolve().parents[2]
        for rel in ("tests/sofa/test_delivery.py",
                    "tests/sofa/test_criterion_checks.py",
                    "tests/sofa/test_criterion_checks_guard.py"):
            try:
                compile((root / rel).read_text(encoding="utf8"), rel, "exec")
            except SyntaxError as exc:
                self.fail(f"{rel} no longer compiles: {exc}")

