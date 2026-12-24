"""Project-level gateway optimizer: setting, OpenRouter routing and dashboard control."""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from sofa import dashboard, dashboard_control, gateway, gateway_optimizer, project_planner


DEEPSEEK = "deepseek/deepseek-v4.1-flash-1214"


def _project(repo: Path, optimizer: str | None = None) -> None:
    (repo / ".sofa").mkdir(parents=True, exist_ok=True)
    config = {"workflow": "shared:sofa-native.json", "skills": {},
              "models": {"planner": DEEPSEEK}}
    if optimizer is not None:
        config["gateway_optimizer"] = optimizer
    (repo / ".sofa" / "project.json").write_text(json.dumps(config), encoding="utf-8")


def _request(port: int, method: str, path: str, body: bytes | None = None,
             headers: dict[str, str] | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


class OptimizerSettingTests(unittest.TestCase):
    def test_missing_setting_defaults_to_speed_and_accepts_speed_or_cost(self):
        self.assertEqual(gateway_optimizer.normalize(" cost "), "cost")
        self.assertEqual(gateway_optimizer.normalize("SPEED"), "speed")
        for bad in ("fast", "", None, True, 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gateway_optimizer.normalize(bad)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.assertEqual(gateway_optimizer.current(repo), "speed")
            _project(repo)
            self.assertEqual(gateway_optimizer.current(repo), "speed")
            _project(repo, "cost")
            self.assertEqual(gateway_optimizer.current(repo), "cost")

    def test_set_optimizer_persists_without_disturbing_other_project_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _project(repo)
            result = gateway_optimizer.set_optimizer(repo, "cost")
            self.assertEqual(result, {"gateway_optimizer": "cost"})
            stored = json.loads((repo / ".sofa" / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["gateway_optimizer"], "cost")
            self.assertEqual(stored["workflow"], "shared:sofa-native.json")
            self.assertEqual(stored["models"], {"planner": DEEPSEEK})
            with self.assertRaises(ValueError):
                gateway_optimizer.set_optimizer(repo, "slowish")
            self.assertEqual(gateway_optimizer.current(repo), "cost")

    def test_project_selection_accepts_the_setting_and_rejects_unknown_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _project(repo, "cost")
            from sofa import project_config
            cfg, _source, _shared = project_config.selection(repo)
            self.assertEqual(cfg["gateway_optimizer"], "cost")
            stored = json.loads((repo / ".sofa" / "project.json").read_text(encoding="utf-8"))
            stored["gateway_optimizer"] = "turbo"
            (repo / ".sofa" / "project.json").write_text(json.dumps(stored), encoding="utf-8")
            with self.assertRaises(ValueError):
                project_config.selection(repo)


class ProviderRoutingTests(unittest.TestCase):
    def test_cost_sort_uses_cheapest_offer_and_keeps_catalog_caps(self):
        extra = gateway_optimizer.request_extra_body(DEEPSEEK, "cost", context_tokens=10)
        self.assertIsNotNone(extra)
        provider = extra["provider"]
        self.assertEqual(provider["sort"], "price")
        self.assertFalse(provider["allow_fallbacks"])
        self.assertEqual(provider["max_price"], {"prompt": 0.034, "completion": 0.60})
        self.assertNotIn("preferred_max_latency", provider)
        self.assertNotIn("preferred_min_throughput", provider)

    def test_speed_uses_latency_for_small_context_and_throughput_for_large_context(self):
        small = gateway_optimizer.request_extra_body(DEEPSEEK, "speed", context_tokens=1000)
        large = gateway_optimizer.request_extra_body(
            DEEPSEEK, "speed", context_tokens=gateway_optimizer.LARGE_CONTEXT_TOKENS)
        self.assertEqual(small["provider"]["sort"], "latency")
        self.assertEqual(large["provider"]["sort"], "throughput")
        self.assertFalse(small["provider"]["allow_fallbacks"])
        self.assertFalse(large["provider"]["allow_fallbacks"])

    def test_non_openrouter_or_unknown_alias_has_no_provider_preferences(self):
        self.assertIsNone(gateway_optimizer.provider_preferences("unknown-model", "cost", 10))
        self.assertIsNone(gateway_optimizer.request_extra_body("unknown-model", "cost"))

    def test_context_estimate_grows_with_messages_and_tools(self):
        small = gateway_optimizer.estimate_context_tokens([{"role": "user", "content": "hi"}])
        large = gateway_optimizer.estimate_context_tokens(
            [{"role": "user", "content": "x" * (gateway_optimizer.LARGE_CONTEXT_TOKENS * 2)}])
        with_tools = gateway_optimizer.estimate_context_tokens(
            [{"role": "user", "content": "hi"}], [{"type": "function", "name": "inspect"}])
        self.assertLess(small, gateway_optimizer.LARGE_CONTEXT_TOKENS)
        self.assertGreaterEqual(large, gateway_optimizer.LARGE_CONTEXT_TOKENS)
        self.assertGreater(with_tools, small)


class ModelRequestOptimizerTests(unittest.TestCase):
    def _fake(self, seen):
        def post(url, headers, payload, timeout, **kwargs):
            seen.append(dict(payload))
            return ({"model": DEEPSEEK, "id": "receipt",
                     "usage": {"prompt_tokens": 3, "completion_tokens": 2},
                     "choices": []}, {})
        return post

    def test_static_model_routes_per_project_setting_and_context_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _project(repo, "cost")
            op = {"base": "http://127.0.0.1:1/v1", "model": DEEPSEEK, "timeout": 5}
            model = project_planner.StaticModel(op, repo=repo)
            route = {"model": DEEPSEEK, "options": {}}
            seen = []
            with mock.patch.object(project_planner, "local_json", side_effect=self._fake(seen)):
                model.infer("r1", route, [{"role": "user", "content": "small"}], 10)
            self.assertEqual(seen[-1]["extra_body"]["provider"]["sort"], "price")
            self.assertFalse(seen[-1]["extra_body"]["provider"]["allow_fallbacks"])

            _project(repo, "speed")
            with mock.patch.object(project_planner, "local_json", side_effect=self._fake(seen)):
                model.infer("r2", route, [{"role": "user", "content": "small"}], 10)
                model.infer("r3", route, [{"role": "user", "content":
                                           "x" * (gateway_optimizer.LARGE_CONTEXT_TOKENS * 2)}], 10)
            self.assertEqual(seen[-2]["extra_body"]["provider"]["sort"], "latency")
            self.assertEqual(seen[-1]["extra_body"]["provider"]["sort"], "throughput")

    def test_litellm_gateway_infer_attaches_provider_preferences(self):
        route = {"provider": "openrouter", "model": DEEPSEEK, "options": {}}
        client = gateway.LiteLLM("http://127.0.0.1:1", "key", None,
                                 {"dep": (DEEPSEEK, route)}, 5, optimizer="cost")
        seen = []

        def post(url, headers, payload, timeout, **kwargs):
            seen.append(dict(payload))
            return ({"model": DEEPSEEK, "id": "receipt",
                     "usage": {"prompt_tokens": 3, "completion_tokens": 2, "cost": 0.001},
                     "choices": [{"finish_reason": "stop", "message": {"role": "assistant",
                                                                       "content": "ok"}}]},
                    {"x-litellm-call-id": "req", "x-litellm-model-id": "dep"})

        with mock.patch.object(gateway, "local_json", side_effect=post):
            receipt, actual, tin, tout, choices = client.infer(
                "req", route, [{"role": "user", "content": "hi"}], 10)
        self.assertEqual((receipt, actual, tin, tout), ("req", route, 3, 2))
        self.assertEqual(len(choices), 1)
        self.assertEqual(seen[0]["extra_body"]["provider"]["sort"], "price")


class DashboardOptimizerTests(unittest.TestCase):
    def test_settings_collects_and_renders_the_dropdown_in_paths_and_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _project(repo, "cost")
            from sofa import dashboard_m3
            settings = dashboard_m3._collect_settings(repo, {}, repo / "ledger.db",
                                                      repo / "logs")
        self.assertEqual(settings["gateway_optimizer"], "cost")
        rendered = "\n".join(dashboard._render_settings_tab(
            {"settings": settings}, token="tok"))
        self.assertIn("Paths and project", rendered)
        self.assertIn('<form class="gateway-optimizer-form" method="post" action="/api/control">',
                      rendered)
        self.assertIn('name="action" value="set-gateway-optimizer"', rendered)
        self.assertIn('name="token" value="tok"', rendered)
        self.assertIn('name="gateway_optimizer"', rendered)
        self.assertIn('<option value="speed">speed</option>', rendered)
        self.assertIn('<option value="cost" selected>cost</option>', rendered)

    def test_control_surface_writes_the_project_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _project(repo)
            surface = dashboard_control.ControlSurface(repo)
            self.assertEqual(surface.set_gateway_optimizer("cost"),
                             {"gateway_optimizer": "cost"})
            self.assertEqual(gateway_optimizer.current(repo), "cost")
            with self.assertRaises(ValueError):
                surface.set_gateway_optimizer("fast")
            self.assertEqual(gateway_optimizer.current(repo), "cost")

    def test_control_route_delegates_optimizer_json_and_form(self):
        class Controls:
            def __init__(self):
                self.calls = []

            def set_gateway_optimizer(self, optimizer, actor):
                self.calls.append((optimizer, actor))
                return {"gateway_optimizer": optimizer}

        control = Controls()
        server = dashboard.make_server({"project": "demo", "settings": {"paths": {}}}, None,
                                       control=control, csrf_token="tok")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            origin = f"http://127.0.0.1:{port}"
            body = json.dumps({"action": "set-gateway-optimizer",
                               "gateway_optimizer": "cost"}).encode()
            status, _headers, payload = _request(
                port, "POST", "/api/control", body=body,
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 200, payload)
            self.assertEqual(control.calls, [("cost", "operator")])
            bad = json.dumps({"action": "set-gateway-optimizer"}).encode()
            status, _headers, _payload = _request(
                port, "POST", "/api/control", body=bad,
                headers={"Content-Type": "application/json",
                         "X-Sofa-Control-Token": "tok", "Origin": origin})
            self.assertEqual(status, 400)
            self.assertEqual(len(control.calls), 1)
            form = urlencode({"action": "set-gateway-optimizer",
                              "gateway_optimizer": "speed", "token": "tok"})
            status, headers, _body = _request(
                port, "POST", "/api/control", body=form.encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded",
                         "Origin": origin, "Referer": f"{origin}/settings"})
            self.assertEqual(status, 303)
            self.assertEqual(headers.get("Location"), "/settings")
            self.assertEqual(control.calls[-1], ("speed", "operator"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
