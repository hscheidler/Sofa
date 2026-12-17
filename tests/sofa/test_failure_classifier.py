"""The failure contract the ledger's retirement derives from: transcript reader and classifier."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa.failure import MAX_ERROR_CHARS, MAX_LINE_CHARS, classify, read_worker_error
from diwan import PROJECT_ACTOR, Ledger

ROUTE = {
    "provider": "strata",
    "model": "local-glm",
    "version": "1",
    "options": {"deployment": "local"},
    "input_usd_per_token": 0,
    "output_usd_per_token": 0,
    "max_output_tokens": 4096,
}


def planner_pin(step_log):
    return {
        "item": "sofa-failure-contract",
        "family": "failure-contract",
        "step": "implement",
        "claim_actor": PROJECT_ACTOR,
        "reserve_usd": 0.5,
        "tokens": 4096,
        "iterations": 4,
        "routes": [dict(ROUTE)],
        "step_log": str(step_log),
    }


class FailureContractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.db"
        self.ledger = Ledger.create(str(self.path), 1_000_000, 4_000_000)
        self.addCleanup(self.ledger.close)  # the reused connection holds the file until it is closed
        self.count = 0

    def reopen(self):
        # Ledger opens and closes one connection per transaction, so no handle outlives a call.
        return Ledger(str(self.path))

    def transcript(self, *lines):
        self.count += 1
        path = Path(self.tmp.name) / ("transcript-%d.jsonl" % self.count)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def reserve(self, step_log):
        run = self.ledger.admit([planner_pin(step_log)])
        self.assertIsNotNone(run)
        return run

    def test_worker_error_transcript_is_classified_transient_and_fails_run(self):
        run = self.reserve(self.transcript(
            json.dumps({"event": "issue.claimed", "issue": "sofa-failure-contract"}),
            json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
        ))
        self.ledger.retire_local_attempt(run, "worker exited")
        row = self.reopen().get(run)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error"], "429 rate limit from provider")
        self.assertEqual(row["error_class"], "provider_pre_inference")

    def test_retirement_without_worker_error_records_interrupted(self):
        cases = {
            "no worker.error line": self.transcript(
                json.dumps({"event": "issue.claimed"}),
                json.dumps({"event": "step.started"}),
            ),
            "missing transcript": Path(self.tmp.name) / "absent.jsonl",
        }
        for name, step_log in cases.items():
            with self.subTest(name):
                run = self.reserve(step_log)
                self.ledger.retire_local_attempt(run, "interrupted")
                row = self.reopen().get(run)
                self.assertEqual(row["state"], "failed")
                self.assertEqual(row["error_class"], "interrupted")
                self.assertTrue(row["error"])

    def test_explicit_error_is_classified_on_the_text_that_is_recorded(self):
        run = self.reserve(Path(self.tmp.name) / "absent.jsonl")
        self.ledger.retire_local_attempt(run, "worker exited", error="disk full writing output")
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "disk full writing output")
        self.assertEqual(row["error_class"], "work_contract")

    def test_explicit_error_is_classified_even_when_the_transcript_disagrees(self):
        run = self.reserve(self.transcript(
            json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
        ))
        self.ledger.retire_local_attempt(run, "worker exited", error="disk full writing output")
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "disk full writing output")
        self.assertEqual(row["error_class"], "work_contract")

    def test_explicit_error_with_unreadable_transcript_is_classified_on_its_own_text(self):
        run = self.reserve(self.tmp.name)
        self.ledger.retire_local_attempt(run, "worker exited", error="disk full writing output")
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "disk full writing output")
        self.assertEqual(row["error_class"], "work_contract")

    def test_explicit_transient_error_without_a_transcript_is_transient(self):
        run = self.reserve(Path(self.tmp.name) / "absent.jsonl")
        self.ledger.retire_local_attempt(run, "worker exited", error="429 rate limit from provider")
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "429 rate limit from provider")
        self.assertEqual(row["error_class"], "provider_pre_inference")

    def test_reason_only_retirement_records_interrupted_with_a_nonblank_error(self):
        run = self.reserve(self.transcript(
            json.dumps({"event": "step.started"}),
        ))
        self.ledger.retire_local_attempt(run, "worker exited without a transcript")
        row = self.reopen().get(run)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error_class"], "interrupted")
        self.assertTrue(row["error"])

    def test_explicit_values_win_over_the_transcript(self):
        run = self.reserve(self.transcript(
            json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
        ))
        self.ledger.retire_local_attempt(run, "worker exited", error="watchdog stop",
                                        error_class="interrupted")
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "watchdog stop")
        self.assertEqual(row["error_class"], "interrupted")
        # Explicit error_class values remain authoritative over classification.

    def test_worker_error_is_truncated_to_the_durable_bound(self):
        run = self.reserve(self.transcript(
            json.dumps({"event": "worker.error", "error": "x" * 5000}),
        ))
        self.ledger.retire_local_attempt(run, "worker exited")
        row = self.reopen().get(run)
        self.assertEqual(len(row["error"]), MAX_ERROR_CHARS)
        self.assertEqual(row["error_class"], "work_contract")

    def test_worker_written_content_cannot_abort_retirement(self):
        run = self.reserve(self.transcript('{"event":"worker.error","error":"bad \\ud800 byte"}'))
        self.ledger.retire_local_attempt(run, "worker exited")
        row = self.reopen().get(run)
        self.assertEqual(row["state"], "failed")
        self.assertTrue(row["error"])
        self.assertIsNone(read_worker_error(str(Path(self.tmp.name) / "x") + "\x00y"))
        deep = '{"event":"worker.error","error":' + "[" * 2000 + "]" * 2000 + "}"
        self.assertIsNone(read_worker_error(self.transcript(deep)))

    def test_module_contract_is_pinned_directly(self):
        transcript = self.transcript(
            json.dumps({"event": "worker.error", "error": "first failure"}),
            json.dumps({"event": "worker.error", "error": "last failure"}),
        )
        self.assertEqual(read_worker_error(transcript), "last failure")
        self.assertIsNone(read_worker_error(None))
        self.assertIsNone(read_worker_error(""))
        self.assertIsNone(read_worker_error(str(Path(self.tmp.name) / "missing.jsonl")))
        self.assertIsNone(read_worker_error(self.tmp.name))
        self.assertEqual(classify(None), "interrupted")
        self.assertEqual(classify("   "), "interrupted")
        self.assertEqual(classify("Model unavailable before inference: node pool"), "provider_pre_inference")
        self.assertEqual(classify("settings_reload required"), "provider_pre_inference")
        self.assertEqual(classify("segmentation fault"), "work_contract")

    def test_documented_signals_are_classified(self):
        cases = {
            "model unavailable": "provider_pre_inference",
            "deployment unavailable": "provider_pre_inference",
            "interrupted turn": "provider_timeout",
            "request timeout": "provider_timeout",
            "timed out waiting for the worker": "provider_timeout",
            "429 too many requests": "provider_pre_inference",
            "provider rate_limit exceeded": "provider_pre_inference",
            "MODEL_UNAVAILABLE: node pool": "provider_pre_inference",
            "settings reload in progress": "provider_pre_inference",
            "sqlite3.OperationalError: database is locked": "provider_pre_inference",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)

    def test_every_documented_signal_is_classified_on_its_own(self):
        cases = {
            "model unavailable": "provider_pre_inference",
            "model_unavailable": "provider_pre_inference",
            "deployment unavailable": "provider_pre_inference",
            "deployment_unavailable": "provider_pre_inference",
            "rate limit": "provider_pre_inference",
            "rate_limit": "provider_pre_inference",
            "interrupted turn": "provider_timeout",
            "interrupted_turn": "provider_timeout",
            "timeout": "provider_timeout",
            "timed out": "provider_timeout",
            "settings reload": "provider_pre_inference",
            "settings_reload": "provider_pre_inference",
            "database is locked": "provider_pre_inference",
            "unreconciled provider request": "provider_pre_inference",
            "run not admitted or project paused": "provider_pre_inference",
            "project settings changed": "provider_pre_inference",
            "too many requests": "provider_pre_inference",
            "no inference": "provider_pre_inference",
            "connection": "provider_pre_inference",
            "bad gateway": "provider_pre_inference",
            "gateway upstream error": "provider_pre_inference",
            "did not return a single complete response": "output_contract",
            "did not return plain assistant text": "output_contract",
            "did not finish the answer": "output_contract",
            "assistant reply is not a single json object": "output_contract",
            "tool-call markup as final text": "output_contract",
            "unexpected tools or non-text provider output": "output_contract",
            "incomplete handover": "output_contract",
            "unknown protection verdict": "output_contract",
            "unknown test integrity": "output_contract",
            "missing text": "output_contract",
            "edit would overwrite": "output_contract",
            "empty response": "output_contract",
            "non-json response": "output_contract",
            "your last reply was not one json object": "output_contract",
            "your last reply was not a json object": "output_contract",
            "your last reply is missing these required keys": "output_contract",
            "your last reply has the wrong value type": "output_contract",
            "your last reply was rejected": "output_contract",
            "expected list: criteria": "output_contract",
            "plan leaves a criterion uncovered": "output_contract",
            "unknown criterion or forward/cyclic dependency": "output_contract",
            "new subcommand needs an executable criterion that runs it": "output_contract",
            "protection may only touch tests: src/ottoman/store.py": "output_contract",
            "cannot lock ref 'refs/remotes/origin/main'": "provider_pre_inference",
            "git -c exited 128: git@codeberg.org: Permission denied (publickey).": "provider_pre_inference",
            "Forgejo: Internal Server Connection Error; Failed to update public key": "provider_pre_inference",
            "fatal: Could not read from remote repository.": "provider_pre_inference",
            "cited path absent at base revision: implement.py:1996": "output_contract",
            "cited symbol not defined: src/sofa/promote.py:472-507:": "output_contract",
            "cited range past EOF: f.py:9999": "output_contract",
            "cited test case not found: tests/x.py:Missing.test_x": "output_contract",
            "cited source unreadable at base revision: f.py": "output_contract",
            "cited source unparseable at base revision: f.py": "output_contract",
            "citation gate needs the base-revision snapshot": "output_contract",
            "stopped before completion": "provider_timeout",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify("worker reported " + text), expected)

    def test_a_truncated_provider_answer_defers_instead_of_failing_the_item(self):
        self.assertEqual(classify("Refused: provider did not finish the answer (truncated or filtered)"),
                         "output_contract")
        # Keep the retirement classifier and the read-only report's retry-waste category in agreement.
        from sofa import report
        for text in report.TRANSIENT:
            with self.subTest(text=text):
                self.assertEqual(report.failure_class("worker reported " + text), "transient")
                self.assertIn(classify("worker reported " + text),
                              ("provider_pre_inference", "provider_timeout", "output_contract"))

    def test_incidental_429_in_fatal_text_is_not_transient(self):
        for text in ("worker crashed at offset 4290 in the buffer",
                     "read 14290 tokens before the crash",
                     "segmentation fault"):
            with self.subTest(text=text):
                self.assertEqual(classify(text), "work_contract")

    def test_explicit_error_is_truncated_to_the_durable_bound(self):
        run = self.reserve(Path(self.tmp.name) / "absent.jsonl")
        self.ledger.retire_local_attempt(run, "worker exited", error="x" * 5000)
        row = self.reopen().get(run)
        self.assertEqual(len(row["error"]), MAX_ERROR_CHARS)
        self.assertEqual(row["error_class"], "work_contract")

    def test_explicit_error_does_not_open_the_transcript(self):
        calls = []
        real = read_worker_error

        def counting(step_log):
            calls.append(step_log)
            return real(step_log)

        run = self.reserve(self.transcript(
            json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
        ))
        with mock.patch("sofa.failure.read_worker_error", counting):
            self.ledger.retire_local_attempt(run, "worker exited", error="disk full writing output")
        self.assertEqual(calls, [])
        row = self.reopen().get(run)
        self.assertEqual(row["error"], "disk full writing output")
        self.assertEqual(row["error_class"], "work_contract")
        # Control: the same stubbed reader is reached on the no-explicit-error path, so the empty
        # call list above is a real short-circuit and not a detached patch.
        sibling = self.reserve(self.transcript(
            json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
        ))
        with mock.patch("sofa.failure.read_worker_error", counting):
            self.ledger.retire_local_attempt(sibling, "worker exited")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.reopen().get(sibling)["error_class"], "provider_pre_inference")

    def test_retirement_clears_an_unreconciled_pause_with_a_live_peer_request_pending(self):
        # One timed-out step pauses the ledger; retiring its interrupted request resolves that uncertainty even
        # though another active step still has its normal request in flight.
        def reserve(item):
            log = self.transcript(json.dumps({"event": "issue.claimed", "issue": item}))
            run = self.ledger.admit([{**planner_pin(log), "item": item, "family": item}])
            self.assertIsNotNone(run)
            return run, self.ledger.begin_request(run, ROUTE, 5, 5)

        timed_out, timed_out_request = reserve("sofa-timed-out")
        live, live_request = reserve("sofa-live")
        with self.assertRaisesRegex(Exception, "unreconciled"):
            self.ledger.cancel(timed_out, "TimeoutError: timed out")
        self.ledger.retire_local_attempt(timed_out, "TimeoutError: timed out")
        self.assertIsNone(self.ledger.paused_reason())
        states = {q["id"]: q["state"] for q in self.ledger.usage(timed_out) + self.ledger.usage(live)}
        self.assertEqual(states, {timed_out_request: "interrupted", live_request: "pending"})
        self.assertNotIn(timed_out_request, [q["id"] for q in self.ledger.usage(live)])

    def test_a_second_unretired_cancelled_request_keeps_the_pause_until_retired(self):
        log = self.transcript(json.dumps({"event": "issue.claimed", "issue": "sofa-pair"}))
        first = self.ledger.admit([{**planner_pin(log), "item": "sofa-first", "family": "sofa-first"}])
        second = self.ledger.admit([{**planner_pin(log), "item": "sofa-second", "family": "sofa-second"}])
        self.ledger.begin_request(first, ROUTE, 5, 5)
        self.ledger.begin_request(second, ROUTE, 5, 5)
        for run in (first, second):
            with self.assertRaisesRegex(Exception, "unreconciled"):
                self.ledger.cancel(run, "TimeoutError: timed out")
        self.ledger.retire_local_attempt(first, "TimeoutError: timed out")
        self.assertEqual(self.ledger.paused_reason(), "unreconciled provider request")
        self.ledger.retire_local_attempt(second, "TimeoutError: timed out")
        self.assertIsNone(self.ledger.paused_reason())

    def test_oversized_unterminated_line_is_skipped_without_aborting_retirement(self):
        path = Path(self.tmp.name) / "huge.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": "worker.error", "error": "earlier failure"}) + "\n")
            handle.write('{"event":"worker.error","error":"')
            chunk = "x" * (1 << 16)
            for _ in range((MAX_LINE_CHARS // len(chunk)) + 2):
                handle.write(chunk)
        self.assertEqual(read_worker_error(path), "earlier failure")
        run = self.reserve(path)
        self.ledger.retire_local_attempt(run, "worker exited")
        row = self.reopen().get(run)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error"], "earlier failure")

    def test_pre_column_ledger_migrates_and_doubly_migrated_ledger_opens(self):
        # c7-progress-written: a pre-column ledger (no runs.progress) opens with the
        # nullable column added, retire_local_attempt persists progress, and a second
        # migration of the same file (duplicate column) still opens and reads it.
        pre_path = str(Path(self.tmp.name) / "pre-column-ledger.db")
        db = sqlite3.connect(pre_path)
        try:
            db.executescript(
                """
                CREATE TABLE pool(soft INTEGER,hard INTEGER,period INTEGER,paused TEXT,reset_at INTEGER);
                CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, family TEXT, step TEXT, pin TEXT,
                 period INTEGER, ceiling INTEGER, tokens INTEGER, iterations INTEGER, state TEXT,
                 trace TEXT UNIQUE, output TEXT, report TEXT,
                 timestamp TEXT DEFAULT CURRENT_TIMESTAMP, error TEXT, error_class TEXT);
                CREATE TABLE requests(id TEXT PRIMARY KEY,run TEXT,route TEXT,
                 max_input INTEGER,max_output INTEGER,state TEXT,receipt TEXT UNIQUE,actual TEXT,
                 input INTEGER,output INTEGER,cost INTEGER);
                CREATE TABLE corrections(item TEXT,round_id TEXT,cap INTEGER,PRIMARY KEY(item,round_id));
                CREATE TABLE events(at TEXT DEFAULT CURRENT_TIMESTAMP,kind TEXT,detail TEXT);
                INSERT INTO pool VALUES(1000000000000000000,4000000000000000000,1,NULL,NULL);
                """
            )
            db.commit()
        finally:
            db.close()
        first = Ledger(pre_path)
        try:
            with first.transaction() as conn:
                columns = {r["name"] for r in conn.execute("PRAGMA table_info(runs)")}
            self.assertIn("progress", columns)
            transcript = self.transcript(
                json.dumps({"event": "worker.error", "error": "429 rate limit from provider"}),
            )
            run = first.admit([planner_pin(transcript)])
            self.assertIsNotNone(run)
            first.retire_local_attempt(run, "worker exited", progress=1)
            row = first.get(run)
            self.assertEqual(row["state"], "failed")
            self.assertEqual(row["progress"], 1)
            sibling = first.admit([planner_pin(transcript)])
            first.retire_local_attempt(sibling, "worker exited")
            self.assertIsNone(first.get(sibling)["progress"])
        finally:
            first.close()
        second = Ledger(pre_path)
        try:
            self.assertEqual(second.get(run)["progress"], 1)
        finally:
            second.close()


class TransientForgeSignalTests(unittest.TestCase):
    def test_a_busy_forge_message_is_classified_transient(self):
        # The transient wording must survive into failure.classify so the merge step is retried, not held.
        self.assertEqual(classify("forge merge is temporarily unavailable and will be retried: HTTP 405 "
                                  "Please try again later"), "provider_pre_inference")
        self.assertEqual(classify("Please try again later"), "provider_pre_inference")
        self.assertEqual(classify("Merge conflict"), "work_contract")


if __name__ == "__main__":
    unittest.main()
