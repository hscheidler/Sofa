"""The classification model override: a local flat-rate classifier for the classification steps only."""
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Refused

from sofa import project_planner
from sofa.project_planner import classifier_op

OP = {"model": "deepseek/deepseek-v4.1-flash-1017", "input_usd_per_token": 2e-8, "output_usd_per_token": 2e-7,
      "classifier_model": "strata", "classifier_input_usd_per_token": 0, "classifier_output_usd_per_token": 0,
      "pools": {"classification": ["strata"]}}


class ClassifierOpTests(unittest.TestCase):
    def test_classification_steps_use_the_local_classifier_at_zero_cost(self):
        for step in ("separate-defects", "classify", "classify-indirect"):
            got = classifier_op(OP, step)
            self.assertEqual(got["model"], "strata")
            self.assertEqual((got["input_usd_per_token"], got["output_usd_per_token"]), (0, 0))

    def test_other_steps_keep_the_planner(self):
        for step in ("dedupe", "define-done", "plan-tasks", "understand-problem", "scope-check"):
            self.assertEqual(classifier_op(OP, step)["model"], OP["model"])

    def test_no_classifier_configured_leaves_the_op_unchanged(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        self.assertEqual(classifier_op(op, "separate-defects")["model"], op["model"])


class DefineDoneIndependenceTests(unittest.TestCase):
    def test_define_done_rebases_onto_the_verifier_model_and_rates(self):
        op = {"model": "deepseek/implementer", "verifier_model": "z-ai/verifier",
              "input_usd_per_token": 2e-8, "output_usd_per_token": 2e-7,
              "verifier_input_usd_per_token": 5e-8, "verifier_output_usd_per_token": 3e-7,
              "output": 1024, "verifier_output": 4096}
        got = project_planner.define_done_op(op)
        self.assertEqual(got["model"], "z-ai/verifier")
        self.assertEqual((got["input_usd_per_token"], got["output_usd_per_token"]), (5e-8, 3e-7))
        self.assertEqual(got["output"], 4096)
        self.assertEqual(op["model"], "deepseek/implementer")
        self.assertEqual(project_planner.define_done_op({**op, "verifier_model": None}), {**op, "verifier_model": None})

    def test_steps_and_health_name_the_verifier_for_define_done(self):
        p = {"project": "sofa",
             "processes": [{"name": "operations-planning", "in": "operations",
                            "graph": "define-done", "out": "ready-for-implementation"}],
             "steps": {"define-done": {"mechanism": "model", "skill": "define-done"}}}
        op = {"model": "deepseek/implementer", "verifier_model": "z-ai/verifier", "timeout": 60}
        files = {"x/define-done/SKILL.md": Path("a")}
        versions = {key: "v" for key in files}
        template = {"processes": ["operations-planning"], "profile": "sofa"}
        with patch.object(project_planner, "bindings",
                          lambda *a: (op, p, files, versions, "stamp", "sofa", "sofa")), \
                patch.object(project_planner, "project_models", lambda *a: {}):
            got = project_planner.steps(Path("/repo"), {"models": {}}, template)
        self.assertEqual(got["operations-planning.define-done"]["model"], "z-ai/verifier")
        with patch.object(project_planner, "state_dir", lambda repo: Path("/state")), \
                patch.object(project_planner, "read_json", lambda path: op), \
                patch.object(project_planner, "local_file", lambda folder, name: Path("/state") / name), \
                patch.object(project_planner, "select_model", lambda private, operator, slot: operator), \
                patch.object(project_planner, "check_model", lambda op: None), \
                patch.object(project_planner, "check_research", lambda op: None), \
                patch.object(project_planner, "ledger_status", lambda repo: (None, None, None)):
            self.assertEqual(project_planner.health(Path("/repo"), step="define-done")[0], "z-ai/verifier")


class SelectModelRefusalTests(unittest.TestCase):
    """select_model driven directly: other suite callers patch it away, so the approved-slot contract had no sensor."""

    def test_an_unapproved_slot_outside_the_pool_is_refused_by_name(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017",
              "classifier_deployments": {"a/x": {"deployment": "dep-a"}}}
        with self.assertRaisesRegex(Refused, "classifier not in approved pool"):
            project_planner.select_model(None, op, "z-ai/unapproved")

    def test_a_missing_classifier_deployments_key_is_refused_the_same(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        with self.assertRaisesRegex(Refused, "classifier not in approved pool"):
            project_planner.select_model(None, op, "z-ai/unapproved")

    def test_an_approved_slot_rebases_the_gateway_and_carries_the_deployment(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017",
              "classifier_deployments": {"z-ai/approved": "dep-1"}, "classifier_gateway": "https://gw"}
        with patch.object(project_planner, "classifier_headers", lambda private: {"Authorization": "Bearer t"}):
            got = project_planner.select_model(None, op, "z-ai/approved")
        self.assertEqual((got["base"], got["model"], got["deployment"]), ("https://gw", "z-ai/approved", "dep-1"))
        self.assertEqual(got["gateway_headers"], {"Authorization": "Bearer t"})

    def test_no_slot_or_the_planner_slot_returns_the_op_unchanged(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        self.assertIs(project_planner.select_model(None, op, None), op)
        self.assertIs(project_planner.select_model(None, op, op["model"]), op)

    def test_the_refusal_guard_body_stays_in_select_model(self):
        body = inspect.getsource(project_planner.select_model)
        self.assertIn('raise Refused("classifier not in approved pool")', body)
        self.assertIn('op.get("classifier_deployments", {})', body)


class ClassificationPoolResolutionGuard(unittest.TestCase):
    """protect-tests guards for sofa-0354d6a4a4ef693f293f8d673be1fb71 (criterion C4).

    test_a_classifier_step_resolves_to_the_classification_pool_member: a research.CLASSIFIERS
    step yields the pools.classification member (default = first), never op["classifier_model"]
    or the planner op. Red at base: classifier_op reads op["classifier_model"]
    (src/sofa/project_planner.py:219-230) and the only sensor,
    ClassifierOpTests.test_classification_steps_use_the_local_classifier_at_zero_cost,
    pins the alias form. test_a_two_member_pool_yields_two_slots_with_pool_default_labels:
    the pooled separate-defects descriptor offers both members and labels the step with the
    pool default; red at base because the pooled branch keys off op["classifier_deployments"]
    (src/sofa/project_planner.py:125-129). test_the_second_slot_resolves_to_the_hosted_base:
    select_model admits the second member and yields that member's base; red at base because
    select_model refuses any slot outside op["classifier_deployments"]
    (src/sofa/project_planner.py:210-216)."""

    def test_a_classifier_step_resolves_to_the_classification_pool_member(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017",
              "pools": {"classification": ["strata", "z-ai/glm-5.3-flash"]}}
        for step in ("separate-defects", "classify", "classify-indirect"):
            self.assertEqual(classifier_op(op, step)["model"], "strata")

    def test_a_two_member_pool_yields_two_slots_with_pool_default_labels(self):
        p = {"project": "sofa",
             "processes": [{"name": "internal-intake", "in": "internal-issues",
                            "graph": "separate-defects -> dedupe"}],
             "steps": {"separate-defects": {"mechanism": "model", "skill": "route-work-item"},
                       "dedupe": {"mechanism": "model", "skill": "identify-duplicates"}}}
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "timeout": 60,
              "pools": {"classification": ["strata", "z-ai/glm-5.3-flash"]}}
        files = {"x/route-work-item/SKILL.md": Path("a"), "x/identify-duplicates/SKILL.md": Path("b")}
        versions = {key: "v" for key in files}
        template = {"processes": ["internal-intake"], "profile": "sofa"}
        with patch.object(project_planner, "bindings",
                          lambda *a: (op, p, files, versions, "stamp", "sofa", "sofa")), \
                patch.object(project_planner, "project_models", lambda *a: {}):
            got = project_planner.steps(Path("/repo"), {"models": {}}, template)
        descriptor = got["internal-intake.separate-defects"]
        self.assertEqual(descriptor["model"], "strata")
        self.assertEqual(descriptor["slots"], ["strata", "z-ai/glm-5.3-flash"])

    def test_the_second_slot_resolves_to_the_hosted_base(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "base": "http://127.0.0.1:1/v1",
              "pools": {"classification": ["strata", "z-ai/glm-5.3-flash"]}}
        with patch.object(project_planner, "classifier_headers", lambda private: {}):
            slot = project_planner.select_model(Path("/state"), op, "z-ai/glm-5.3-flash")
        self.assertEqual(slot["model"], "z-ai/glm-5.3-flash")
        self.assertNotEqual(slot["base"], op["base"])

    def test_the_second_slot_carries_the_gateway_base(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "base": "http://127.0.0.1:1/v1",
              "classifier_gateway": "http://127.0.0.1:2/v1",
              "pools": {"classification": ["strata", "z-ai/glm-5.3-flash"]}}
        with patch.object(project_planner, "classifier_headers", lambda private: {}):
            slot = project_planner.select_model(Path("/state"), op, "z-ai/glm-5.3-flash")
        self.assertEqual(slot["base"], op["classifier_gateway"])

    def test_a_raw_planner_model_in_the_pool_does_not_override_the_explicit_classifier(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata",
              "pools": {"classification": ["strata", "deepseek/deepseek-v4.1-flash-1017"]}}
        self.assertEqual(classifier_op(op, "separate-defects")["model"], "strata")

    def test_steps_labels_a_classification_step_with_the_explicit_classifier(self):
        p = {"project": "sofa",
             "processes": [{"name": "internal-intake", "in": "internal-issues",
                            "graph": "separate-defects"}],
             "steps": {"separate-defects": {"mechanism": "model", "skill": "route-work-item"}}}
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "timeout": 60,
              "classifier_model": "strata",
              "pools": {"classification": ["strata", "deepseek/deepseek-v4.1-flash-1017"]}}
        files = {"x/route-work-item/SKILL.md": Path("a")}
        versions = {key: "v" for key in files}
        template = {"processes": ["internal-intake"], "profile": "sofa"}
        with patch.object(project_planner, "bindings",
                          lambda *a: (op, p, files, versions, "stamp", "sofa", "sofa")), \
                patch.object(project_planner, "project_models", lambda *a: {}):
            got = project_planner.steps(Path("/repo"), {"models": {}}, template)
        self.assertEqual(got["internal-intake.separate-defects"]["model"], "strata")

    def test_a_resolved_pool_member_keeps_the_slot_model(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata",
              "pools": {"classification": ["strata", "deepseek/deepseek-v4.1-flash-1017"]}}
        with patch.object(project_planner, "classifier_headers", lambda private: {}):
            slot = project_planner.select_model(Path("/state"), op, "deepseek/deepseek-v4.1-flash-1017")
        self.assertEqual(classifier_op(slot, "separate-defects", resolved=True)["model"],
                         "deepseek/deepseek-v4.1-flash-1017")

    def test_a_classifier_model_outside_the_pool_is_refused_by_name(self):
        from diwan import Refused
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata-v2",
              "pools": {"classification": ["strata"]}}
        with self.assertRaisesRegex(Refused, "strata-v2.*pools.classification"):
            classifier_op(op, "separate-defects")

    def test_check_model_refuses_a_pooled_slot_without_a_gateway_base(self):
        from diwan import Refused
        for op in ({"model": "strata"}, {"model": "strata", "base": ""}):
            with self.subTest(op=op):
                with self.assertRaisesRegex(Refused, "strata.*classifier_gateway"):
                    project_planner.check_model(op)

    def test_a_pool_less_op_keeps_the_deployments_fallback_slots(self):
        # Pin the preserved base branch: with classifier_deployments and neither
        # pools.classification nor classifier_model, steps() emits slots
        # [planner model, deployment ids] exactly as the removed inline branch did,
        # and daily_requests rides along with the slots.
        p = {"project": "sofa",
             "processes": [{"name": "internal-intake", "in": "internal-issues",
                            "graph": "separate-defects"}],
             "steps": {"separate-defects": {"mechanism": "model", "skill": "route-work-item"}}}
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "timeout": 60,
              "classifier_deployments": {"mirror-a": "dep-a"}}
        files = {"x/route-work-item/SKILL.md": Path("a")}
        versions = {key: "v" for key in files}
        template = {"processes": ["internal-intake"], "profile": "sofa"}
        for daily in ({}, {"mirror-a": 5}):
            with self.subTest(daily=daily), \
                    patch.object(project_planner, "bindings",
                                 lambda *a: (op, p, files, versions, "stamp", "sofa", "sofa")), \
                    patch.object(project_planner, "project_models",
                                 lambda *a: {"daily_requests": daily}):
                got = project_planner.steps(Path("/repo"), {"models": {}}, template)
            descriptor = got["internal-intake.separate-defects"]
            self.assertEqual(descriptor["slots"], [op["model"], "mirror-a"])
            self.assertEqual(descriptor["model"], op["model"])
            if daily:
                self.assertEqual(descriptor["daily_requests"], daily)
            else:
                self.assertNotIn("daily_requests", descriptor)


class DeliveryModelDescriptorTests(unittest.TestCase):
    def test_merge_conflict_descriptor_names_the_model_the_worker_actually_calls(self):
        p = {"project": "sofa",
             "processes": [{"name": "validate-and-merge", "in": ["pull-request"],
                            "graph": "adversarial-review -> merge-conflict -> merge"}],
             "steps": {"adversarial-review": {"skill": "review-change-coordinator"},
                       "merge-conflict": {"skill": "merge-conflict"}, "merge": {}}}
        op = {"model": "deepseek/implementer", "verifier_model": "z-ai/verifier", "timeout": 600}
        files = {"x/review-change-coordinator/SKILL.md": Path("a"),
                 "x/merge-conflict/SKILL.md": Path("b")}
        versions = {key: "v" for key in files}
        template = {"processes": ["validate-and-merge"], "profile": "sofa"}
        with patch.object(project_planner, "bindings",
                          lambda *a: (op, p, files, versions, "stamp", "sofa", "sofa")), \
                patch.object(project_planner, "project_models", lambda *a: {}):
            got = project_planner.steps(Path("/repo"), {"models": {}}, template)
        self.assertEqual(got["validate-and-merge.adversarial-review"]["model"], "z-ai/verifier")
        self.assertEqual(got["validate-and-merge.merge-conflict"]["model"], "deepseek/implementer")
        for spec in got.values():
            self.assertEqual(spec["declared_profile"], "sofa")
            self.assertEqual(spec["resolved_profile"], "sofa")


class HealthLabelTests(unittest.TestCase):
    """The step is claimed, health-checked and (so) labelled with the model that will actually run it."""

    def health(self, step, op):
        with patch.object(project_planner, "state_dir", lambda repo: Path("/state")), \
                patch.object(project_planner, "read_json", lambda path: op), \
                patch.object(project_planner, "local_file", lambda folder, name: Path("/state") / name), \
                patch.object(project_planner, "select_model", lambda private, operator, slot: operator), \
                patch.object(project_planner, "check_model", lambda op: None), \
                patch.object(project_planner, "check_research", lambda op: None), \
                patch.object(project_planner, "ledger_status", lambda repo: (None, None, None)):
            return project_planner.health(Path("/repo"), step=step)

    def test_a_classification_step_is_health_checked_and_labelled_with_the_classifier(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata",
              "classifier_input_usd_per_token": 0, "classifier_output_usd_per_token": 0}
        for step in ("separate-defects", "classify", "classify-indirect"):
            with self.subTest(step=step):
                self.assertEqual(self.health(step, op)[0], "strata")

    def test_a_non_classification_step_keeps_the_planner(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017", "classifier_model": "strata"}
        self.assertEqual(self.health("dedupe", op)[0], "deepseek/deepseek-v4.1-flash-1017")

    def test_without_a_classifier_the_planner_is_kept(self):
        op = {"model": "deepseek/deepseek-v4.1-flash-1017"}
        self.assertEqual(self.health("classify", op)[0], "deepseek/deepseek-v4.1-flash-1017")


class StaticModelGatewayErrorTests(unittest.TestCase):
    """A gateway/upstream 5xx or a request timeout is a refusal before a completion: defer, do not fail the item."""

    @staticmethod
    def _error(code):
        import io
        from urllib.error import HTTPError
        return HTTPError("http://127.0.0.1:1/v1/chat/completions", code, "x", {}, io.BytesIO(b""))

    def test_a_gateway_5xx_or_timeout_defers_instead_of_failing(self):
        from sofa.gateway import NotDispatched
        op = dict(base="http://127.0.0.1:1/v1", model="strata", timeout=5, json_mode=True)
        model = project_planner.StaticModel(op, None, schema=None, research=False)
        route = dict(model="strata", options={})
        for code in (500, 502, 503, 504, 408):
            with self.subTest(code=code), \
                    patch.object(project_planner, "local_json", side_effect=self._error(code)):
                with self.assertRaises(NotDispatched):
                    model.infer("req", route, [{"role": "user", "content": "q"}], 10)

    def test_a_routing_404_defers_instead_of_failing(self):
        # LiteLLM answers 404 before inference when it cannot route the request at all (the model is not served,
        # or no upstream endpoint satisfies the route's price cap). The delivery worker uses this class with no
        # `deployment`, so the refusal must be recognized regardless: nothing was generated or spent, and a fatal
        # exit leaves the request pending and pauses the pool, which cascaded into holds when a pricing 404 hit a
        # delivery step.
        from sofa.gateway import NotDispatched
        op = dict(base="http://127.0.0.1:1/v1", model="z-ai/astral-x", timeout=5, json_mode=True)
        model = project_planner.StaticModel(op, None, schema=None, research=False)
        route = dict(model="z-ai/astral-x", options={})
        for code in (401, 403, 404):
            with self.subTest(code=code), \
                    patch.object(project_planner, "local_json", side_effect=self._error(code)):
                with self.assertRaises(NotDispatched):
                    model.infer("req", route, [{"role": "user", "content": "q"}], 10)


    def test_a_provider_that_refuses_structured_output_retries_without_it(self):
        # Enabling json_mode must not become a new failure on a provider without structured outputs: a 400 that
        # names the parameter is retried once without it (the post-hoc normalizer still enforces the shape).
        import io
        from urllib.error import HTTPError
        op = dict(base="http://127.0.0.1:1/v1", model="z-ai/astral-x", timeout=5, json_mode=True)
        model = project_planner.StaticModel(op, None, schema={"type": "object"}, research=False)
        model.json_mode = True
        route = dict(model="z-ai/astral-x", options={})
        data = {"model": "z-ai/astral-x", "id": "receipt",
                "usage": {"prompt_tokens": 4, "completion_tokens": 2}, "choices": []}
        refusal = HTTPError("http://x", 400, "Bad Request", {},
                            io.BytesIO(b'{"error": {"message": "response_format is not supported"}}'))
        seen = []

        def fake(url, headers, payload, timeout, **kwargs):
            seen.append(dict(payload))          # snapshot: infer mutates the same dict between attempts
            if len(seen) == 1:
                raise refusal
            return (data, {})

        with patch.object(project_planner, "local_json", side_effect=fake):
            model.infer("req", route, [{"role": "user", "content": "q"}], 10)
        self.assertEqual(len(seen), 2)
        self.assertIn("response_format", seen[0])
        self.assertNotIn("response_format", seen[1])

    def test_a_successful_response_records_provider_reported_cost(self):
        op = dict(base="http://127.0.0.1:1/v1", model="z-ai/astral-x", timeout=5)
        model = project_planner.StaticModel(op, None, schema=None, research=False)
        route = dict(model="z-ai/astral-x", options={})
        data = {"model": "z-ai/astral-x", "id": "receipt-cost",
                "usage": {"prompt_tokens": 4, "completion_tokens": 2, "cost": 0.000012},
                "choices": [{"finish_reason": "stop"}]}
        with patch.object(project_planner, "local_json", return_value=(data, {})):
            model.infer("req-cost", route, [{"role": "user", "content": "q"}], 10)
        self.assertEqual(model.reported_costs, {"req-cost": 0.000012})


class RetrospectiveAggregationTests(unittest.TestCase):
    """A step that makes several metered runs records each run's retrospective, one JSON object per line."""

    @staticmethod
    def _row(step_log, run, retro):
        return {"id": run, "trace": run, "item": "sofa-x", "step": "adversarial-review",
                "pin": json.dumps({"step_log": str(step_log)}),
                "output": json.dumps({"retrospective": retro})}

    def test_each_run_of_a_step_appends_its_own_retrospective(self):
        from sofa.project_planner import LocalTraces
        with tempfile.TemporaryDirectory() as tmp:
            step_log = Path(tmp) / "step-abc.jsonl"
            step_log.write_text("", encoding="utf-8")
            traces = LocalTraces(Path(tmp) / "private")
            first, second = {"fit": "one", "notes": "first"}, {"fit": "two", "notes": "second"}
            sidecar = step_log.with_suffix(".retro.jsonl")
            traces.publish(self._row(step_log, "run-1", first), [])
            traces.publish(self._row(step_log, "run-2", second), [])
            self.assertEqual([json.loads(line) for line in sidecar.read_text().splitlines()], [first, second])
            # A replay of the first run matches a line already present and adds nothing: the ledger already
            # refuses a replayed run whose output changed, so the sidecar is an aggregate, not the guard.
            traces.publish(self._row(step_log, "run-1", first), [])
            self.assertEqual([json.loads(line) for line in sidecar.read_text().splitlines()], [first, second])

    def test_a_single_run_step_keeps_the_one_object_sidecar(self):
        from sofa.project_planner import LocalTraces
        with tempfile.TemporaryDirectory() as tmp:
            step_log = Path(tmp) / "step-def.jsonl"
            step_log.write_text("", encoding="utf-8")
            retro = {"fit": "one", "notes": "only"}
            LocalTraces(Path(tmp) / "private").publish(self._row(step_log, "run-1", retro), [])
            sidecar = step_log.with_suffix(".retro.jsonl")
            self.assertEqual(json.loads(sidecar.read_text()), retro)
            self.assertEqual(len(sidecar.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
