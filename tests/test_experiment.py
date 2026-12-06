import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa.backup import publish
from sofa.experiment import _backup_due
from sofa.experiment_report import WEEK, summarize
from sofa.ledger import Ledger, Refused


def checkpoint():
    return dict(manifest=dict(kind="fixture", offered=["src"], limits={}, base="base", todo_sha256="digest"),
                started_at="2026-01-01T00:00:00+00:00", observed_at="2026-01-08T00:00:00+00:00",
                supervised_seconds=WEEK-1, peak_wip=1, peak_open_deliveries=0, ref="base",
                items={"src": dict(status="open", step="human-gate", reason="manual approval", children=[], head=None)},
                pool=dict(soft=80, hard=100, spent=0, paused=None, period=1), holds={}, problems=[], runs=[],
                requests=[], deliveries=[], prepared_deliveries=[], active_event=None, corrections=[], repeated_checks=[])


class ExperimentReports(unittest.TestCase):
    def test_live_backup_deadline_uses_acknowledged_point_not_attempt_or_receipt_time(self):
        manifest = dict(kind="live-chufu", limits={"recovery_limits": {"backup_interval": "1m"}})
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger.create(Path(tmp)/"ledger.db", 1, 2)
            archive = Path(tmp)/"sample"
            archive.write_bytes(b"fixture")
            point = {"id": "point", "timestamp": 1000}
            with self.assertRaisesRegex(Refused, "acknowledgment"):
                publish(ledger, archive, point, lambda *_: "mismatch")
            def due(at):
                with ledger.transaction() as db, patch("sofa.experiment.time.time", return_value=at):
                    return _backup_due(db, manifest)
            self.assertTrue(due(1000))
            publish(ledger, archive, point, lambda _, h: h["sha256"])
            self.assertFalse(due(1060))
            self.assertTrue(due(1061))

    def test_seven_day_boundary_excludes_downtime_and_does_not_exhaust_a_gate(self):
        p = checkpoint()
        before = summarize(p)
        self.assertIsNone(before["stop_reason"])
        self.assertEqual(before["blocked"], {"src": "manual approval"})
        p["supervised_seconds"] += 1
        self.assertEqual(summarize(p)["stop_reason"], "seven-day-window")
        self.assertEqual(summarize(p)["unfinished"], ["src"])
        p["observed_at"] = "2026-01-01T03:00:00+00:00"
        p["supervised_seconds"] = 3600
        p["items"]["src"].update(status="closed", step="closed", reason=None)
        self.assertEqual(summarize(p)["stop_reason"], "backlog-complete")
        for key, value in (("holds", {"capacity": ["src"]}), ("active_event", {"id": "pending"}),
                           ("pool", dict(p["pool"], paused="budget-exhausted"))):
            self.assertIsNone(summarize({**p, key: value})["stopped_at"])

    def test_planned_source_with_missing_or_parked_child_is_not_exhausted(self):
        p = checkpoint()
        p["items"]["src"].update(step="planned", children=["child"], reason=None)
        with self.assertRaisesRegex(Refused, "missing or unrelated"):
            summarize(p)
        p["items"]["child"] = dict(step="parked", reason="correction limit", status="open", head="candidate")
        r = summarize(p)
        self.assertIsNone(r["stop_reason"])
        self.assertEqual(r["parked"], {"child": "correction limit"})
        self.assertEqual(r["accepted_merges"], 0)

    def test_metered_attempts_across_periods_distinguish_waste_from_resume(self):
        p = checkpoint()
        run = dict(item="src", step="dedupe", period=1, tokens=100, iterations=2, ceiling=40,
                   head=None, round=None, verdict=None, repeat_key="same-input")
        p["runs"] = [dict(run, id="first", state="failed"), dict(run, id="next", state="done"),
                     dict(run, id="open", state="reserved", period=2, repeat_key="different")]
        q = dict(state="settled", input=4, output=2, cost=7)
        p["requests"] = [dict(q, run="first"), dict(q, run="next"), dict(run="open", state="not-sent"),
                         dict(run="open", state="pending")]
        p["pool"]["period"] = 2
        r = summarize(p)
        self.assertEqual((r["usage"]["input_tokens"], r["usage"]["output_tokens"], r["usage"]["iterations"]),
                         (8, 4, 4))
        self.assertEqual(r["spend_by_period_pico_usd"], {1: 14, 2: 0})
        self.assertEqual((r["available_pico_usd"], r["reserved_pico_usd"]), (60, 40))
        self.assertEqual(r["waste"]["repeated_model_runs"], [dict(run="first", item="src", pico_usd=7, tokens=6)])
        self.assertEqual(r["unresolved_runs"], ["open"])
        copied = copy.deepcopy(p)
        copied["pool"]["spent"] = 7
        with self.assertRaisesRegex(Refused, "pool"):
            summarize(copied)
