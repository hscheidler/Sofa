"""The cross-attempt research digest: a research step killed at its deadline leaves its inspection evidence for
the next attempt of the same step, so the work is not repeated from scratch."""

import json
import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from sofa import research
from sofa.research import research_carry


def _event(kind, **fields):
    return json.dumps({"event": kind, **fields})


def _tool_call(call_id, command):
    return _event("provider.response", body={"choices": [{"message": {"tool_calls": [
        {"id": call_id, "function": {"name": "inspect_source", "arguments": json.dumps({"command": command})}}]}}]})


class ResearchCarryTests(unittest.TestCase):
    def _log(self, *lines):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        handle.write("\n".join(lines) + "\n")
        handle.close()
        return handle.name

    def test_it_records_each_command_and_its_output_in_order(self):
        path = self._log(
            _tool_call("a", "git log"), _event("tool.result", tool_call_id="a", body={"output": "abc\n def"}),
            _tool_call("b", "grep x"), _event("tool.result", tool_call_id="b", body={"output": "x:1"}))
        out = research_carry(path)
        self.assertIn("`git log` -> abc def", out)   # whitespace collapses to one line
        self.assertIn("`grep x` -> x:1", out)

    def test_a_log_with_no_tool_results_yields_nothing(self):
        self.assertEqual(research_carry(self._log(_event("provider.request", body={}))), "")

    def test_it_keeps_the_newest_evidence_when_over_the_limit(self):
        lines = [_event("tool.result", tool_call_id=str(i), body={"output": "o" * 200}) for i in range(20)]
        out = research_carry(self._log(*lines), limit=300)
        self.assertLessEqual(len(out), 300)
        self.assertTrue(out)                          # the digest is nonempty, not a sliced-away stub


class RememberResearchTests(unittest.TestCase):
    class _Store:
        def __init__(self, item):
            self.item = item

        def issue(self, iid):
            return self.item

        def update(self, iid, *, metadata=None, **kwargs):
            self.item["metadata"] = metadata

    def test_it_persists_the_digest_on_the_item(self):
        from sofa.runner import _remember_research
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        handle.write("\n".join([_tool_call("a", "git log"),
                                _event("tool.result", tool_call_id="a", body={"output": "HEAD"})]) + "\n")
        handle.close()
        store = self._Store({"id": "sofa-x", "metadata": {"sofa": {"next_step": "classify"}}})
        _remember_research(store, "sofa-x", handle.name)
        self.assertIn("`git log` -> HEAD", store.item["metadata"]["sofa"]["research_carry"])
        # A log with no evidence leaves the item untouched rather than writing an empty carry.
        empty = self._Store({"id": "sofa-x", "metadata": {"sofa": {}}})
        _remember_research(empty, "sofa-x", handle.name.replace(".jsonl", "-missing.jsonl"))
        self.assertEqual(empty.item["metadata"]["sofa"], {})


@unittest.skipUnless(hasattr(research, "research_python"), "activates when research_python lands in sofa.research")
class ResearchPythonOrderTests(unittest.TestCase):
    """C5-resolver-order: SOFA_RESEARCH_PYTHON (executable) wins, then <tools>/lib/sofa/venvs/runtime/bin/python,
    then <tools>/pycheck/bin/python, then shutil.which("python3"); None when nothing resolves. Static os.access
    checks only, no subprocess probe; <tools> is SOFA_TOOLS."""

    ENV_KEYS = ("SOFA_TOOLS", "SOFA_RESEARCH_PYTHON")

    def _exe(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n", encoding="utf-8")
        path.chmod(0o755)
        return str(path)

    def _plain(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n", encoding="utf-8")
        return str(path)

    @contextmanager
    def _resolver_env(self, tools=None, env_python=None, on_path=None):
        env = {k: v for k, v in os.environ.items() if k not in self.ENV_KEYS}
        if tools is not None:
            env["SOFA_TOOLS"] = tools
        if env_python is not None:
            env["SOFA_RESEARCH_PYTHON"] = env_python
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(research.shutil, "which", return_value=on_path):
            yield

    def test_the_research_python_env_wins_over_the_tools_and_the_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            self._exe(tools / "lib/sofa/venvs/runtime/bin/python")
            self._exe(tools / "pycheck/bin/python")
            on_path = self._exe(tools / "path/python3")
            chosen = self._exe(tools / "elsewhere/python")
            with self._resolver_env(str(tools), env_python=chosen, on_path=on_path):
                self.assertEqual(research.research_python(), chosen)

    def test_a_non_executable_research_python_env_falls_through(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            venv = self._exe(tools / "lib/sofa/venvs/runtime/bin/python")
            dead = self._plain(tools / "dead/python")
            with self._resolver_env(str(tools), env_python=dead):
                self.assertEqual(research.research_python(), venv)

    def test_the_tools_venv_runtime_python_wins_over_pycheck_and_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            venv = self._exe(tools / "lib/sofa/venvs/runtime/bin/python")
            self._exe(tools / "pycheck/bin/python")
            on_path = self._exe(tools / "path/python3")
            with self._resolver_env(str(tools), on_path=on_path):
                self.assertEqual(research.research_python(), venv)

    def test_the_tools_pycheck_python_is_the_next_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            pycheck = self._exe(tools / "pycheck/bin/python")
            on_path = self._exe(tools / "path/python3")
            with self._resolver_env(str(tools), on_path=on_path):
                self.assertEqual(research.research_python(), pycheck)

    def test_without_tools_binaries_python3_comes_from_the_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            on_path = self._exe(Path(tmp) / "path/python3")
            with self._resolver_env(str(Path(tmp) / "empty"), on_path=on_path):
                self.assertEqual(research.research_python(), on_path)

    def test_with_nothing_resolved_anywhere_the_result_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._resolver_env(str(Path(tmp) / "empty"), on_path=None):
                self.assertIsNone(research.research_python())

    def test_a_non_executable_venv_candidate_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            self._plain(tools / "lib/sofa/venvs/runtime/bin/python")
            pycheck = self._exe(tools / "pycheck/bin/python")
            with self._resolver_env(str(tools)):
                self.assertEqual(research.research_python(), pycheck)

    def test_the_resolver_probes_no_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            venv = self._exe(tools / "lib/sofa/venvs/runtime/bin/python")
            with self._resolver_env(str(tools)), \
                    mock.patch.object(research.subprocess, "run",
                                      side_effect=AssertionError("research_python stays a static check")):
                self.assertEqual(research.research_python(), venv)


class SandboxCommandUntouchedGuard(unittest.TestCase):
    """Promised boundary: research_python lands beside sandbox_command without touching its bwrap selection; the
    research interpreter never enters the sandbox argv."""

    def test_sandbox_command_still_selects_bwrap_and_never_carries_the_research_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            bwrap = Path(tmp) / "bwrap"
            bwrap.write_text("#!/bin/sh\n", encoding="utf-8")
            bwrap.chmod(0o755)
            other = Path(tmp) / "research-python"
            other.write_text("#!/bin/sh\n", encoding="utf-8")
            other.chmod(0o755)
            env = {k: v for k, v in os.environ.items() if k != "SOFA_RESEARCH_PYTHON"}
            env["SOFA_RESEARCH_PYTHON"] = str(other)
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(research.shutil, "which", return_value=str(bwrap)):
                argv = research.sandbox_command()
        self.assertIn(str(bwrap), argv)
        self.assertNotIn(str(other), argv)
        self.assertIn("--clearenv", argv)


if __name__ == "__main__":
    unittest.main()
