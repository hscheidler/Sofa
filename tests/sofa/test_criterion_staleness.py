"""Sensors for sofa.citations.staleness (task sofa-9ff5924c5e206a7989b93f8959361a76).

Each case pins one documented note kind or one documented non-effect: notes are
additive observations, the criteria list is never rewritten, and a citation the
pass cannot read becomes a skip with a reason rather than an exception. The
module is new, so these guards are red at base and green once staleness() lands.
"""

import copy
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa.citations import staleness


def _make_tree(files):
    root = tempfile.mkdtemp(prefix="staleness-guard-")
    for rel, content in files.items():
        path = os.path.join(root, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    return root


def _criterion(cid, text):
    return {
        "id": cid,
        "kind": "executable",
        "check": text,
        "expected": "exit 0",
        "artifact": "mod.py",
    }


class CountDriftCase(unittest.TestCase):
    def test_count_claim_against_records_names_both_numbers(self):
        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c1", "expect 1127 passed at head")]
        result = staleness(tree, criteria, records={"counts": {"passed": 918}})
        counts = [note for note in result["notes"] if note["kind"] == "count"]
        self.assertEqual(len(counts), 1)
        self.assertIn("1127", counts[0]["message"])
        self.assertIn("918", counts[0]["message"])

    def test_absent_counts_skips_instead_of_guessing(self):
        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c1b", "expect 1127 passed at head")]
        result = staleness(tree, criteria)
        self.assertEqual(result["notes"], [])
        reasons = [entry["reason"] for entry in result["skipped"]]
        self.assertTrue(any("counts" in reason for reason in reasons))

    def test_pair_claim_names_the_drifted_total(self):
        """An X/Y claim whose passed figure agrees still names the drifted total."""
        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c1c", "suite at 918/1000 at head")]
        result = staleness(
            tree, criteria, records={"counts": {"passed": 918, "total": 1875}}
        )
        counts = [note for note in result["notes"] if note["kind"] == "count"]
        self.assertEqual(len(counts), 1)
        self.assertIn("918/1000", counts[0]["message"])
        self.assertIn("918/1875", counts[0]["message"])
        self.assertIn("1875", counts[0]["head"])


class RangeDriftCase(unittest.TestCase):
    def test_symbol_outside_the_cited_range_emits_a_range_note(self):
        body = "".join(f"filler_{index} = {index}\n" for index in range(1, 40))
        body += "\n\ndef late_symbol():\n    return 1\n"
        tree = _make_tree({"mod.py": body})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c2", "mod.py:1-5 declares late_symbol for the gate"),
        ]
        result = staleness(tree, criteria)
        notes = [note for note in result["notes"] if note["kind"] == "range"]
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["symbol"], "late_symbol")
        self.assertEqual(notes[0]["path"], "mod.py")
        self.assertIn("late_symbol", notes[0]["head"])

    def test_symbol_inside_the_cited_range_emits_no_note(self):
        tree = _make_tree({"mod.py": "def kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c2b", "mod.py:1-2 defines kept")]
        self.assertEqual(staleness(tree, criteria)["notes"], [])

    def test_range_past_eof_stays_silent(self):
        """Past-EOF is resolve()'s refusal; staleness reports drift only."""
        tree = _make_tree({"mod.py": "def kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c2c", "mod.py:1-9999 declares kept")]
        result = staleness(tree, criteria)
        self.assertEqual(result["notes"], [])
        self.assertEqual(result["checked"], 1)


class LiteralDriftCase(unittest.TestCase):
    def test_literal_differs_from_head_emits_a_literal_note(self):
        tree = _make_tree({"mod.py": "BYTES_PER_TOKEN_FLOOR = 2\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c3", "mod.py:1 keeps BYTES_PER_TOKEN_FLOOR = 3 per token"),
        ]
        result = staleness(tree, criteria)
        literals = [note for note in result["notes"] if note["kind"] == "literal"]
        self.assertEqual(len(literals), 1)
        self.assertEqual(literals[0]["claimed"], 3)
        self.assertEqual(literals[0]["head_value"], 2)
        self.assertIn("BYTES_PER_TOKEN_FLOOR = 2", literals[0]["head"])

    def test_literal_that_head_agrees_with_emits_no_note(self):
        tree = _make_tree({"mod.py": "BYTES_PER_TOKEN_FLOOR = 2\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c3b", "mod.py:1 keeps BYTES_PER_TOKEN_FLOOR = 2 per token"),
        ]
        self.assertEqual(staleness(tree, criteria)["notes"], [])


class CleanCase(unittest.TestCase):
    def test_clean_criterion_returns_the_four_keys_and_no_notes(self):
        tree = _make_tree({"mod.py": "def kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c4", "mod.py:1-2 defines kept")]
        result = staleness(tree, criteria)
        for key in ("head", "notes", "checked", "skipped"):
            self.assertIn(key, result)
        self.assertEqual(result["notes"], [])
        self.assertEqual(result["head"], tree)
        self.assertEqual(result["checked"], 1)


class NoRewriteCase(unittest.TestCase):
    def test_criteria_list_is_unchanged_after_the_pass(self):
        tree = _make_tree({
            "mod.py": "BYTES_PER_TOKEN_FLOOR = 2\n\ndef kept():\n    return 1\n",
        })
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c5a", "mod.py:1-1 quotes BYTES_PER_TOKEN_FLOOR = 3"),
            _criterion("c5b", "mod.py:2-3 defines kept; expect 1127 passed"),
        ]
        before = copy.deepcopy(criteria)
        result = staleness(tree, criteria, records={"counts": {"passed": 918}})
        self.assertEqual(criteria, before)
        kinds = [note["kind"] for note in result["notes"]]
        self.assertIn("literal", kinds)
        self.assertIn("count", kinds)


class GuardsParamCase(unittest.TestCase):
    """The signature promises guards=(): cited guard paths are inspected."""

    def test_guard_paths_are_inspected_and_counted(self):
        tree = _make_tree({"mod.py": "value = 1\n", "guard.py": "g = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        result = staleness(
            tree,
            [_criterion("cg", "mod.py:1 owns the value")],
            guards=("guard.py",),
        )
        self.assertEqual(result["checked"], 2)
        self.assertEqual(result["notes"], [])

    def test_an_unreadable_guard_path_skips_with_a_reason(self):
        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        result = staleness(
            tree,
            [_criterion("cg2", "mod.py:1 owns the value")],
            guards=("absent.py",),
        )
        reasons = {entry["path"]: entry["reason"] for entry in result["skipped"]}
        self.assertIn("absent.py", reasons)
        self.assertEqual(result["checked"], 2)


class SkippedCase(unittest.TestCase):
    def test_absent_and_symlinked_paths_skip_with_a_reason(self):
        tree = _make_tree({"real.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        os.symlink(os.path.join(tree, "real.py"), os.path.join(tree, "link.py"))
        criteria = [
            _criterion("c8", "absent.py:1-2 and link.py:1-2 own the value"),
        ]
        result = staleness(tree, criteria)
        reasons = {entry["path"]: entry["reason"] for entry in result["skipped"]}
        self.assertIn("absent.py", reasons)
        self.assertIn("link.py", reasons)
        self.assertTrue(reasons["absent.py"])
        self.assertTrue(reasons["link.py"])
        self.assertEqual(result["notes"], [])

    def test_unreadable_source_skips_without_raising(self):
        tree = _make_tree({"real.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with mock.patch("sofa.citations._read_text", return_value=None):
            result = staleness(tree, [_criterion("c8b", "real.py:1-1 owns value")])
        self.assertIsInstance(result, dict)
        reasons = {entry["path"]: entry["reason"] for entry in result["skipped"]}
        self.assertIn("real.py", reasons)
        self.assertIn("unreadable", reasons["real.py"])
        self.assertEqual(result["notes"], [])


class ReuseContractCase(unittest.TestCase):
    """Design boundary: staleness sits beside resolve and reuses the helpers."""

    def test_staleness_reuses_the_scanner_helpers(self):
        import sofa.citations as citations_module

        for helper in (
            "_tokens",
            "_is_citation",
            "_is_safe",
            "_RANGE_RE",
            "_check_range",
            "_read_text",
        ):
            self.assertTrue(hasattr(citations_module, helper), helper)
        self.assertTrue(callable(citations_module.staleness))


class ScannerReuseCase(unittest.TestCase):
    """The reuse promise is call-level: helpers are called, not copied."""

    def test_staleness_section_references_the_scanner_helpers(self):
        import inspect

        import sofa.citations as citations_module

        source = inspect.getsource(citations_module.staleness)
        source += inspect.getsource(citations_module._staleness_tokens)
        source += inspect.getsource(citations_module._inspect)
        source += inspect.getsource(citations_module._range_note)
        source += inspect.getsource(citations_module._literal_note)
        source += inspect.getsource(citations_module._count_note)
        needles = (
            "_tokens(",
            "_is_citation(",
            "_is_safe(",
            "_RANGE_RE",
            "_read_text(",
        )
        for needle in needles:
            self.assertIn(needle, source, needle)


class ContextCase(unittest.TestCase):
    """Done criterion c6: Worker.context for verify-done sets ctx['criterion_staleness']
    with notes for a stale criterion and notes == [] for a clean one.

    Red until the implement turn calls staleness() on the worktree head inside
    Worker.context; differential proof reverts that assignment and expects failure.
    The fixture is deliberately criterion-shaped, not implementation-shaped.
    """

    def _worker(self):
        import sofa.implement as implement_module

        worker = implement_module.Worker.__new__(implement_module.Worker)
        worker.git = lambda *a, **k: "head"
        worker.sources = lambda tree, m: {}
        worker.citation_gaps = lambda tree, m: {}
        worker.test_inventory = lambda tree: []
        worker.test_inventory_revision = lambda tree: "head"
        # The protect-tests leg drives the shared context leg, which also calls test_files(tree);
        # a str fixture tree cannot take tree / "tests", so that supplier is stubbed like the rest.
        worker.test_files = lambda tree: []
        return worker

    def _sofa_meta(self, criteria, last_check):
        return {
            "done_criteria": criteria,
            "touchpoints": ["mod.py"],
            "impl": {"base": "head", "last_check": last_check, "guards": []},
        }

    def test_stale_criterion_yields_nonempty_notes(self):
        tree = _make_tree({"mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c6s", "mod.py:1 keeps FLOOR = 3 per token; expect 1127 passed at head"),
        ]
        last_check = {"passed": True, "checks": [
            {"name": "unit-tests", "exit": 0, "counts": {"passed": 3, "total": 3}},
        ]}
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        ctx = self._worker().context(task, self._sofa_meta(criteria, last_check), "verify-done", tree)
        block = ctx["criterion_staleness"]
        self.assertIn("notes", block)
        self.assertTrue(block["notes"], "stale criterion must produce at least one note")

    def test_clean_criterion_yields_no_notes(self):
        tree = _make_tree({"mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c6c", "mod.py:1 keeps FLOOR = 2 per token"),
        ]
        last_check = {"passed": True, "checks": [
            {"name": "unit-tests", "exit": 0, "counts": {"passed": 3, "total": 3}},
        ]}
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        ctx = self._worker().context(task, self._sofa_meta(criteria, last_check), "verify-done", tree)
        block = ctx["criterion_staleness"]
        self.assertEqual(block["notes"], [])
        for key in ("head", "notes", "checked", "skipped"):
            self.assertIn(key, block)

    def test_protect_tests_leg_also_gets_the_staleness_block(self):
        """Review finding ctx-protect-tests-leg-unpinned: the shared protect-tests/verify-done branch
        sets ctx['criterion_staleness'] for both steps, so the protect-tests leg needs its own sensor."""
        tree = _make_tree({"mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c6t", "mod.py:1 keeps FLOOR = 2 per token")]
        last_check = {"passed": True, "checks": [
            {"name": "unit-tests", "exit": 0, "counts": {"passed": 3, "total": 3}},
        ]}
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        ctx = self._worker().context(task, self._sofa_meta(criteria, last_check), "protect-tests", tree)
        block = ctx["criterion_staleness"]
        for key in ("head", "notes", "checked", "skipped"):
            self.assertIn(key, block)
        self.assertEqual(block["notes"], [])

    def test_count_only_drift_reaches_the_context_pass(self):
        """Review finding ctx-staleness-wiring-underpinned: the criterion literal matches head, so the
        runner's own check counts are the only note source; dropping the records= wiring leaves notes empty.

        Red at base via the missing ctx key, and red on a head that calls staleness() without records=,
        because the literal and range legs both stay silent for this criterion.
        """
        tree = _make_tree({"mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c6n", "mod.py:1 keeps FLOOR = 2 per token; expect 1127 passed at head"),
        ]
        last_check = {"passed": True, "checks": [
            {"name": "unit-tests", "exit": 0, "counts": {"passed": 3, "total": 3}},
        ]}
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        ctx = self._worker().context(task, self._sofa_meta(criteria, last_check), "verify-done", tree)
        kinds = [note["kind"] for note in ctx["criterion_staleness"]["notes"]]
        self.assertIn("count", kinds)

    def test_guard_paths_reach_the_context_pass(self):
        """Review finding ctx-staleness-wiring-underpinned: impl guards are inspected at context level, so a
        declared guard path adds a checked file; dropping the guards= wiring leaves checked at 1.

        Red at base via the missing ctx key, and red on a head that calls staleness() without guards=.
        """
        tree = _make_tree({"mod.py": "value = 1\n", "guard.py": "g = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c6g", "mod.py:1 owns the value")]
        meta = self._sofa_meta(criteria, {"passed": True, "checks": []})
        meta["impl"]["guards"] = [{"criterion": "c6g", "path": "guard.py", "case": "GuardCase.test_value"}]
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        block = self._worker().context(task, meta, "verify-done", tree)["criterion_staleness"]
        self.assertEqual(block["checked"], 2)
        self.assertEqual(block["notes"], [])


class VerificationPersistenceCase(unittest.TestCase):
    """Review finding verification-persistence-unpinned: a verify-done turn stores the staleness block
    in impl['verification'] beside the verdicts it already persists.

    Red if the `verification.setdefault("criterion_staleness", ...)` line at the verify-done accept site
    is dropped or renamed: the stored record then carries no block and the lookup raises, so the
    persisted verification keeps this sensor.
    """

    def _worker(self):
        import sofa.implement as implement_module

        worker = implement_module.Worker.__new__(implement_module.Worker)
        worker.git = lambda *a, **k: "head"
        worker.integrity_boundary = lambda *a, **k: "head^"
        worker.test_integrity = lambda *a, **k: "sensors-intact"
        return worker

    def test_verify_done_turn_persists_the_staleness_block(self):
        tree = _make_tree({"mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [_criterion("c6p", "mod.py:1 keeps FLOOR = 2 per token")]
        m = {
            "done_criteria": criteria,
            "touchpoints": ["mod.py"],
            "impl": {
                "base": "head",
                "head": "head",
                "implement_head": "head",
                "guards": [{"criterion": "c6p", "path": "mod.py", "case": "GuardCase.test_floor"}],
                "guard_proofs": [{"criterion": "c6p", "case": "GuardCase.test_floor", "proof": "pass"}],
            },
        }
        task = {"id": "t1", "title": "t", "description": "", "metadata": {"sofa": {}}}
        out = {
            "integrity": "sensors-intact",
            "criteria": [{"id": "c6p", "verdict": "pass", "evidence": "mod.py:1 keeps FLOOR = 2"}],
        }
        with mock.patch("sofa.implement.check_verification", return_value=True):
            nxt = self._worker().apply_model_step(task, m, "verify-done", out, tree)
        self.assertEqual(nxt, "verify-quality")
        block = m["impl"]["verification"]["criterion_staleness"]
        for key in ("head", "notes", "checked", "skipped"):
            self.assertIn(key, block)
        self.assertEqual(block["notes"], [])


class GitSelfNoneRefusalCase(unittest.TestCase):
    """Review finding git-self-none-refusal-unpinned: Worker.git reaches the force-push guard through the
    class, so an unbuilt worker still gets the named refusal instead of an AttributeError naming the
    wrong defect. Red if the call site goes back to `self._forbid_force_push(args)`."""

    def test_force_push_is_refused_without_a_built_worker(self):
        import sofa.implement as implement_module
        from diwan import Refused

        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with self.assertRaises(Refused) as caught:
            implement_module.Worker.git(None, tree, "push", "--force", "origin", "x")
        self.assertIn("force push is forbidden", str(caught.exception))


class CapCase(unittest.TestCase):
    """Design boundary: cited paths cap at CITATION_MAX and 200KB per file."""


    def test_paths_past_the_cap_and_oversized_files_skip_not_checked(self):
        tree = _make_tree({"mod.py": "value = 1\n"})
        self.addCleanup(shutil.rmtree, tree, True)
        with mock.patch("sofa.citations.CITATION_MAX", 1):
            result = staleness(
                tree, [_criterion("c40a", "mod.py:1 and absent.py:1 own the value")]
            )
        reasons = {entry["path"]: entry["reason"] for entry in result["skipped"]}
        self.assertIn("citation cap reached", reasons["absent.py"])
        with mock.patch("sofa.citations._CITATION_MAX_BYTES", 4):
            over = staleness(tree, [_criterion("c40b", "mod.py:1 owns the value")])
        over_reasons = {entry["path"]: entry["reason"] for entry in over["skipped"]}
        self.assertIn("over size cap", over_reasons["mod.py"])
        self.assertEqual(result["notes"], [])
        self.assertEqual(over["notes"], [])


class ReviewPacketCase(unittest.TestCase):
    """Done criterion c7: the review path computes impl['criterion_staleness'] beside
    the refreshed guards and carries the block in the reviewer packet; a stale
    criterion is visible there and the pre-existing packet keys stay additive.

    Red at base: review() neither persists nor forwards the block, so the runner's
    differential proof reverts the review wiring and expects this case to fail.
    """

    def _review(self):
        tree = _make_tree({
            "mod.py": "FLOOR = 2\n\ndef kept():\n    return 1\n",
            "guard.py": "g = 1\n",
        })
        self.addCleanup(shutil.rmtree, tree, True)
        criteria = [
            _criterion("c7", "mod.py:1 keeps FLOOR = 2 per token; expect 1127 passed at head"),
        ]
        last_check = {"passed": True, "checks": [
            {"name": "unit-tests", "exit": 0, "counts": {"passed": 3, "total": 3}},
        ]}
        guards = [{
            "criterion": "c7",
            "path": "guard.py",
            "case": "ReviewPacketCase.test_stale_criterion_visible_in_packet",
        }]
        task = {"id": "t1", "title": "t", "description": "", "labels": [],
                "metadata": {"sofa": {}}}
        m = {
            "done_criteria": criteria,
            "touchpoints": ["mod.py"],
            "impl": {"base": "base", "last_check": last_check, "guards": guards},
        }
        import sofa.promote as promote_module

        worker = promote_module.Promoter.__new__(promote_module.Promoter)
        worker.resume_pull_request = lambda meta: None
        # Production tree_of returns a Path; the review packet must stringify it before JSON encoding.
        worker.tree_of = lambda meta: Path(tree)
        worker.git = lambda *args, **kwargs: "rev" if "rev-parse" in args else ""
        worker.diff_base = lambda tree_, base, head: base
        worker.perspectives = lambda meta: (["review-behavior"], 1)
        worker.finalize = lambda run, out: None
        worker.log = lambda *args, **kwargs: None
        captured = []

        def fake_turn(issue, step, context, **kwargs):
            captured.append(dict(context))
            return ({"verdict": "LGTM", "findings": [], "evidence": "packet-sensor",
                     "change_risk": "low"}, "run")

        worker.model_turn = fake_turn

        class _Store:
            def update(self, *args, **kwargs):
                return None

        worker.store = _Store()
        nxt = worker.review(task, m)
        return m, captured, nxt, guards, tree

    def test_stale_criterion_visible_in_packet(self):
        m, captured, nxt, guards, tree = self._review()
        # The doubles drive the real review to its accept route, so every captured
        # context below is a packet the reviewers actually receive.
        self.assertEqual(nxt, "merge")
        block = m["impl"]["criterion_staleness"]
        for key in ("head", "notes", "checked", "skipped"):
            self.assertIn(key, block)
        self.assertEqual(block["head"], tree)
        self.assertIsInstance(block["head"], str)
        self.assertEqual(block["checked"], 2)
        self.assertIn("count", [note["kind"] for note in block["notes"]])
        claimed = any("1127" in str(note.get("message", "")) for note in block["notes"])
        self.assertTrue(claimed)
        self.assertTrue(captured)
        for ctx in captured:
            packet = ctx["criterion_staleness"]
            for key in ("head", "notes", "checked", "skipped"):
                self.assertIn(key, packet)
            self.assertEqual(packet["checked"], 2)
            self.assertIn("count", [note["kind"] for note in packet["notes"]])
            packet_claim = any("1127" in str(note.get("message", ""))
                               for note in packet["notes"])
            self.assertTrue(packet_claim)
            # Additive: the staleness block joins the packet, it never replaces a key.
            packet_keys = (
                "task", "title", "description", "criteria", "touchpoints",
                "scope_expansions", "base", "head", "diff", "verification",
                "guards", "guard_rejections", "guard_proofs", "test_inventory",
                "test_inventory_revision", "implementer_responses", "checks",
                "previous_findings",
            )
            for key in packet_keys:
                self.assertIn(key, ctx)
            self.assertEqual(ctx["guards"], guards)
            self.assertEqual(ctx["checks"], m["impl"]["last_check"]["checks"])
            self.assertEqual(ctx["previous_findings"], {})
            # The fixture's git double answers rev-parse with "rev"; the context carries the revision of
            # the fresh collection, not a cached impl snapshot.
            self.assertEqual(ctx["test_inventory"], [])
            self.assertEqual(ctx["test_inventory_revision"], "rev")


if __name__ == "__main__":
    unittest.main()
