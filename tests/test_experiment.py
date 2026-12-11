import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofa.backup import publish
from sofa.chufu import check_models, deployments, main as chufu
from sofa.experiment import _backup_due
from sofa.gateway import LiteLLM
from sofa.experiment_report import WEEK, summarize
from sofa.ledger import Ledger, Refused, encode


def checkpoint():
    return dict(manifest=dict(kind="fixture", offered=["src"], limits={}, base="base", todo_sha256="digest"),
                started_at="2026-01-01T00:00:00+00:00", observed_at="2026-01-08T00:00:00+00:00",
                supervised_seconds=WEEK-1, peak_wip=1, peak_open_deliveries=0, ref="base",
                items={"src": dict(status="open", step="human-gate", reason="manual approval", children=[], head=None)},
                pool=dict(soft=80, hard=100, spent=0, paused=None, period=1), holds={}, problems=[], runs=[],
                requests=[], deliveries=[], prepared_deliveries=[], active_event=None, corrections=[], repeated_checks=[])


class ExperimentReports(unittest.TestCase):
    def test_models_explains_missing_or_empty_operator_file_before_discovery(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, patch("sofa.chufu.InsideChufu"), patch("sofa.chufu.check_models") as discover, \
                patch("sofa.chufu.os.umask"):
            root = Path(tmp)
            (root/"state").mkdir()
            (root/"state"/"origin.json").write_text('{"base":"unused"}')
            operator = root/"path with spaces.yaml"
            with patch("sys.argv", ["chufu", "--instance", tmp, "models", "--operator", str(operator),
                                    "--owner", "operator", "--implementer", "other-model"]):
                with self.assertRaisesRegex(Refused, "operator YAML not found"):
                    chufu()
                operator.touch()
                with self.assertRaisesRegex(Refused, "populated operator YAML"):
                    chufu()
                operator.write_text("soft_limit_usd: 1\n")
                with self.assertRaisesRegex(Refused, "missing operator.strata_model"):
                    chufu()
            discover.assert_not_called()

    def test_local_proxy_bindings_match_each_different_step_ceiling_without_hosted_fallback(self):
        a = dict(provider="strata", model="planner", max_output_tokens=4096)
        b = dict(a, max_output_tokens=8192)
        impl = dict(b, model="implementer")
        bindings = dict(backends={m: "http://127.0.0.1:8080/v1" for m in ("planner", "implementer")},
                        planner={"issues": {"plan": {"routes": [a, dict(a, provider="copilot")]}}},
                        delivery={"verify": {"routes": [b]}, "implement": {"routes": [impl, b]}})
        rows, config = deployments(bindings)
        self.assertEqual(deployments(json.loads(encode(bindings))), (rows, config))
        gw = LiteLLM("http://127.0.0.1:4000", "unused", None, rows, 1)
        for route in (a, b, impl):
            gw.health(route)
        self.assertCountEqual([r["model_info"]["id"] for r in config["model_list"]], rows.keys())
        self.assertEqual(len(rows), 3)

    def test_live_models_need_two_advertised_identities_and_local_servers(self):
        with patch("sofa.chufu.local_json", return_value=({"data": [{"id": "qwen"}]}, {})) as get:
            with self.assertRaisesRegex(Refused, "two genuinely different"):
                check_models({"qwen": "http://127.0.0.1:8080/v1"})
            with self.assertRaisesRegex(Refused, "only local"):
                check_models({"external": "https://example.com/v1", "qwen": "http://127.0.0.1:8080/v1"})
            get.assert_not_called()
            with self.assertRaisesRegex(Refused, "does not advertise"):
                check_models(dict.fromkeys(["qwen", "not-installed"], "http://127.0.0.1:8080/v1"))

    def test_live_backup_deadline_uses_acknowledged_point_not_attempt_or_receipt_time(self):
        manifest = dict(kind="live-chufu", limits={"recovery_limits": {"backup_interval": "1m"}})
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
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
