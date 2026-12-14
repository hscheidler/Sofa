"""The machine-level LiteLLM gateway: binding, catalog-derived config, and safe (idempotent) writes."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa import gateway_admin as gw


class ConfigTests(unittest.TestCase):
    def test_config_rebases_only_the_local_routes_onto_local_base(self):
        config = gw.build_config({"local_base": "http://host.docker.internal:8080/v1"})
        base = {r["model_name"]: r["litellm_params"] for r in config["model_list"]}
        # `strata` (the classification route) is now a hosted openrouter route too, so it is not rebased onto the
        # local base; a local `openai/` route would be. The one shipped catalog now has no local route.
        self.assertEqual(base["strata"]["model"], "openrouter/qwen/qwen4-35b-a3b")
        self.assertNotIn("api_base", base["strata"])
        self.assertEqual(base["deepseek/deepseek-v4.1-flash-1017"]["model"],
                         "openrouter/deepseek/deepseek-v4.1-flash-1017")
        self.assertNotIn("api_base", base["deepseek/deepseek-v4.1-flash-1017"])
        self.assertIn("z-ai/glm-5.3-flash", base)

    def test_write_config_is_idempotent_and_refuses_drift(self):
        config = gw.build_config({})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "litellm.yaml"
            self.assertTrue(gw.write_config(path, config))
            self.assertFalse(gw.write_config(path, config))
            with self.assertRaises(Refused):
                gw.write_config(path, {**config, "litellm_settings": {"cache": True}})
            self.assertTrue(gw.write_config(path, {**config, "litellm_settings": {"cache": True}}, force=True))


class BindingTests(unittest.TestCase):
    def test_endpoint_parts_requires_host_port_and_v1(self):
        self.assertEqual(gw.endpoint_parts("http://127.0.0.1:4123/v1"), ("127.0.0.1", 4123))
        for bad in ("127.0.0.1:4123/v1", "http://127.0.0.1/v1", "http://127.0.0.1:4123", "https://h:1/v1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gw.endpoint_parts(bad)

    def test_binding_round_trips_under_the_machine_home(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"SOFA_GATEWAY_HOME": tmp}):
            binding = {"endpoint": "http://127.0.0.1:4123/v1", "env_file": "/secret.env",
                       "local_base": "http://localhost:8080/v1"}
            gw.save_binding(binding)
            self.assertEqual(gw.load_binding(), binding)
            self.assertEqual(gw.binding_path(), Path(tmp) / "binding.json")
            if os.name != "nt":
                self.assertEqual(gw.binding_path().stat().st_mode & 0o777, 0o600)

    def test_missing_binding_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"SOFA_GATEWAY_HOME": tmp}):
            with self.assertRaises(Refused):
                gw.load_binding()


@unittest.skipIf(os.name == "nt", "POSIX file-mode enforcement")
class EnvFileTests(unittest.TestCase):
    def _write(self, tmp, text, mode=0o600):
        path = Path(tmp) / "sofa-openrouter.env"
        path.write_text(text)
        path.chmod(mode)
        return path

    def test_reads_a_private_env_file_with_the_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "OPENROUTER_API_KEY=sk-test\n# comment\n")
            self.assertEqual(gw.read_env_file(path), {"OPENROUTER_API_KEY": "sk-test"})

    def test_rejects_a_world_readable_file_or_a_missing_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Refused):
                gw.read_env_file(self._write(tmp, "OPENROUTER_API_KEY=sk-test\n", mode=0o644))
            with self.assertRaises(Refused):
                gw.read_env_file(self._write(tmp, "OTHER=1\n"))


class ProbeTests(unittest.TestCase):
    def test_probe_returns_none_when_nothing_answers(self):
        self.assertIsNone(gw.probe("http://127.0.0.1:9/v1", timeout=1))


if __name__ == "__main__":
    unittest.main()
