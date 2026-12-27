"""The cross-attempt research digest: a research step killed at its deadline leaves its inspection evidence for
the next attempt of the same step, so the work is not repeated from scratch."""

import json
import os
import tempfile
import time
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


class SandboxTmpAndInterpreterGuard(unittest.TestCase):
    """Sensors for the tmp bind and the interpreter prepend in sandbox_command
    (src/sofa/research.py:89-128). Each case fails for the wrong change named in its guard
    entry: a dropped or read-only /tmp bind, a lost interpreter PATH prepend, PYTHONPATH
    leaking outside the source branch, or a dropped PYTHONDONTWRITEBYTECODE=1."""

    def _argv(self, tmp=None, python=None, source=None):
        with tempfile.TemporaryDirectory() as tmpdir:
            bwrap = Path(tmpdir) / "bwrap"
            bwrap.write_text("#!/bin/sh\n", encoding="utf-8")
            bwrap.chmod(0o755)
            env = {k: v for k, v in os.environ.items()
                   if k not in ("SOFA_TOOLS", "SOFA_RESEARCH_PYTHON")}
            env["SOFA_TOOLS"] = str(Path(tmpdir) / "absent-tools")
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(research.shutil, "which", return_value=str(bwrap)):
                return research.sandbox_command(source=source, tmp=tmp, python=python)

    @staticmethod
    def _env(argv):
        return {argv[i + 1]: argv[i + 2] for i, part in enumerate(argv) if part == "--setenv"}

    def test_tmp_binds_a_writable_tmp_before_remount_ro(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            scratch = Path(tmpdir) / "scratch"
            scratch.mkdir()
            argv = self._argv(tmp=scratch, python=Path(tmpdir) / "runtime/bin/python",
                              source=Path(tmpdir) / "src")
        self.assertIn("--bind", argv)
        at = argv.index("--bind")
        self.assertEqual((argv[at + 1], argv[at + 2]), (str(scratch), "/tmp"))
        # C1: the bind must sit before the final --remount-ro.
        self.assertLess(at, argv.index("--remount-ro"))
        env = self._env(argv)
        self.assertEqual(env.get("TMPDIR"), "/tmp")
        self.assertEqual(env.get("XDG_CACHE_HOME"), "/tmp")
        self.assertEqual(env.get("PYTHONDONTWRITEBYTECODE"), "1")

    def test_without_tmp_there_is_no_tmp_bind_and_the_default_argv_holds(self):
        argv = self._argv()
        env = self._env(argv)
        self.assertNotIn("--bind", argv)
        self.assertNotIn("TMPDIR", env)
        self.assertNotIn("PYTHONPATH", env)
        self.assertEqual(env["PATH"], "/usr/bin:/bin")
        self.assertEqual(env.get("PYTHONDONTWRITEBYTECODE"), "1")

    def test_python_prepends_its_directory_ahead_of_the_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            python = Path(tmpdir) / "runtime/bin/python"
            argv = self._argv(python=python)
        parts = self._env(argv)["PATH"].split(":")
        self.assertEqual(parts[0], str(python.parent))
        self.assertLess(parts.index(str(python.parent)), parts.index("/usr/bin"))

    def test_pythonpath_is_set_only_inside_the_source_branch(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bound = self._argv(source=Path(tmpdir) / "src")
            plain = self._argv()
            decorated = self._argv(tmp=Path(tmpdir) / "s", python=Path(tmpdir) / "p/bin/python")
        self.assertEqual(self._env(bound).get("PYTHONPATH"), "/source/src")
        for argv in (plain, decorated):
            self.assertNotIn("PYTHONPATH", self._env(argv))

    def test_bytecode_writing_is_disabled_in_every_sandbox(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            argvs = (self._argv(), self._argv(source=Path(tmpdir) / "src"),
                     self._argv(tmp=Path(tmpdir) / "s", python=Path(tmpdir) / "p/bin/python"))
        for argv in argvs:
            self.assertEqual(self._env(argv).get("PYTHONDONTWRITEBYTECODE"), "1")


class InspectDescriptionContractGuard(unittest.TestCase):
    """C11-description-updated. The inspect_source description keeps the promises it already
    documents and, once the runtime contract lands, must state it: python available,
    PYTHONPATH=/source/src when /source is mounted, cwd /source, a 10 s wall, merged stderr
    and a reported exit code."""

    def test_the_inspect_description_states_the_documented_runtime_contract(self):
        text = research.INSPECT["function"]["description"]
        # Kept boundary: the update must not drop what the description documents today.
        self.assertIn("/source", text)
        self.assertIn("Git revision", text)
        self.assertIn("truncated", text)
        self.assertIn("no other branch, remote or network", text)
        self.assertIn("then_answer", text)
        # C11: the documented runtime contract, asserted unconditionally. A conditional guard
        # stayed green when the sentences were deleted from src/sofa/research.py:33-38, so every
        # promised token is required here and removing any one of them turns this guard red.
        low = text.lower()
        self.assertIn("python is available", low)
        self.assertIn("PYTHONPATH=/source/src", text)
        self.assertTrue("cwd" in low or "working directory" in low)
        self.assertTrue("10 s" in text or "10-second" in text or "10 seconds" in low)
        self.assertIn("stderr", low)
        self.assertTrue("exit code" in low or "exit status" in low)


class InspectTmpWiringGuard(unittest.TestCase):
    """C8-tmp-cleanup. Whatever per-attempt tmp inspect() passes to the sandbox is a sibling
    of the source tree (never inside the read-only /source, never the host /tmp), exists
    before the argv is built, and is gone when inspect() returns; host /tmp stays untouched.
    The 10 s wall and the result shape are kept."""

    def test_inspect_wiring_keeps_the_wall_and_passes_a_per_attempt_sibling_tmp(self):
        call = {"name": "inspect_source",
                "arguments": json.dumps({"command": "true", "then_answer": False})}
        seen = {}

        def fake_sandbox(_source=None, **kwargs):
            seen.update(kwargs)
            if seen.get("tmp") is not None:
                seen["tmp_existed_at_call"] = Path(seen["tmp"]).is_dir()
            return ["/bin/true"]

        def fake_run(_argv, **kwargs):
            seen["run_timeout"] = kwargs.get("timeout")
            return mock.Mock(returncode=0)

        with tempfile.TemporaryDirectory() as base:
            source = Path(base) / "source"
            source.mkdir()
            before = frozenset(os.listdir("/tmp"))
            with mock.patch.object(research, "sandbox_command", fake_sandbox), \
                    mock.patch.object(research.subprocess, "run", fake_run):
                result, answer = research.inspect(source, call, time.monotonic() + 60)
            self.assertEqual(frozenset(os.listdir("/tmp")), before)
            # Kept boundary: the run stays on a 10 s wall and the result shape stays.
            self.assertGreater(seen["run_timeout"], 0)
            self.assertLessEqual(seen["run_timeout"], 10)
            self.assertEqual(result.get("exit_code"), 0)
            self.assertFalse(answer)
            self.assertLessEqual({"exit_code", "output", "lines", "truncated"}, set(result))
            self.assertLessEqual(set(result), {"exit_code", "output", "lines", "truncated", "note"})
            # C8: the tmp wiring, asserted unconditionally: dropping the scratch dir or the
            # resolved interpreter from the sandbox call turns this guard red.
            self.assertIsNotNone(seen.get("tmp"), "inspect() must pass a per-attempt tmp")
            tmp = Path(seen["tmp"])
            self.assertEqual(tmp.parent, source.parent)
            self.assertTrue(seen["tmp_existed_at_call"])
            self.assertFalse(tmp.exists())
            resolved = research.research_python()
            if resolved is not None:
                self.assertEqual(seen.get("python"), resolved)


class InspectResourceLimitGuard(unittest.TestCase):
    """C1/C2/C3: the prlimit block inspect() wraps around every research command stays
    complete and in order — the sandbox prefix from sandbox_command(source), then
    /usr/bin/prlimit --as --cpu --nofile --nproc --fsize=CAP+1, then the command handed
    to /bin/sh -c as one verbatim element behind a -- separator. Each case fails for the
    wrong change named in its docstring; the fsize element reads research.CAP so a CAP
    bump does not false-fail."""

    def _argv(self, command):
        recorded = {}

        def recorder(argv, **kwargs):
            recorded["argv"] = argv
            handle = kwargs.get("stdout")
            if handle is not None:
                handle.write(b"ok\n")
            return mock.Mock(returncode=0)

        call = {"name": "inspect_source",
                "arguments": json.dumps({"command": command, "then_answer": False})}
        with mock.patch.object(research, "sandbox_command",
                               lambda source=None, **kw: ["/sentinel/sandbox"]), \
                mock.patch.object(research.subprocess, "run", recorder):
            research.inspect(Path("fixture"), call, time.monotonic() + 10)
        return recorded["argv"]

    def test_prlimit_block_is_pinned(self):
        """C1: dropped, weakened, reordered or extra resource limits fail."""
        argv = self._argv("echo hi")
        self.assertEqual(argv[:7], ["/sentinel/sandbox", "/usr/bin/prlimit", "--as=536870912",
                                    "--cpu=5", "--nofile=64", "--nproc=256",
                                    f"--fsize={research.CAP + 1}"])

    def test_the_command_reaches_sh_c_verbatim_behind_a_separator(self):
        """C2: the -- separator and /bin/sh -c wrapper hold and the command reaches the
        shell as one unsplit element."""
        command = "echo hi; wc -l src/sofa/research.py"
        argv = self._argv(command)
        self.assertEqual(argv[-4:], ["--", "/bin/sh", "-c", command])
        self.assertEqual(argv.count(command), 1)

    def test_the_sandbox_prefix_still_leads_the_prlimit_argv(self):
        """C3: the prefix still comes from sandbox_command(source); nothing is injected
        between it and /usr/bin/prlimit."""
        argv = self._argv("echo hi")
        self.assertEqual(argv[0], "/sentinel/sandbox")
        self.assertEqual(argv[1], "/usr/bin/prlimit")

    def test_no_extra_element_sits_between_the_prefix_and_the_shell_tail(self):
        """C1: the whole argv is exactly prefix + five limits + -- + /bin/sh -c + the command,
        so an extra or missing limit anywhere fails, not only inside the pinned slices."""
        argv = self._argv("echo hi")
        self.assertEqual(argv, ["/sentinel/sandbox", "/usr/bin/prlimit", "--as=536870912",
                                "--cpu=5", "--nofile=64", "--nproc=256",
                                f"--fsize={research.CAP + 1}", "--", "/bin/sh", "-c", "echo hi"])

    def test_the_checked_in_source_keeps_every_limit_and_the_shell_tail(self):
        """C1/C4: read the source from the repository, not only through the imported module, so a
        mutation that deletes a limit from src/sofa/research.py turns this guard red even when an
        installed or stale sofa.research would still answer the runtime probes."""
        candidates = (Path(__file__).resolve().parents[2] / "src/sofa/research.py",
                      Path(getattr(research, "__file__", "")))
        source = next((path for path in candidates if path.is_file()), None)
        self.assertIsNotNone(source, "no src/sofa/research.py to pin the prlimit block")
        flat = " ".join(source.read_text(encoding="utf-8").split())
        for token in ('"/usr/bin/prlimit"', '"--as=536870912"', '"--cpu=5"', '"--nofile=64"',
                      '"--nproc=256"', "--fsize=", '"--", "/bin/sh", "-c"'):
            self.assertIn(token, flat)


class SearchDescriptionGuards(unittest.TestCase):
    """Sensors for the search description and unchanged match shape."""

    def test_description_does_not_claim_open_only_tracker(self):
        description = research.SEARCH["function"]["description"]
        self.assertNotIn("Search the other open issues in this tracker", description)
        self.assertNotIn("other open issues", description.lower())

    def test_description_names_recently_closed_part_of_pool(self):
        description = research.SEARCH["function"]["description"]
        lowered = description.lower()
        self.assertIn("open issues plus issues closed", lowered)
        self.assertIn("closed", lowered)
        self.assertIn("window_seconds", description)
        self.assertNotIn("other open issues", lowered)

    def test_gateway_hint_names_recently_closed_part_of_pool(self):
        gateway = Path(__file__).resolve().parents[2] / "src" / "sofa" / "gateway.py"
        text = gateway.read_text(encoding="utf-8")
        self.assertIn("open issues plus issues closed within the pool window", text)
        self.assertIn("pool is never open-only", text)
        self.assertNotIn("look for other open issues", text.lower())

    def test_search_result_keeps_match_shape(self):
        rows = [{"id": "sofa-1", "title": "Flush durability", "description": "WAL fsync"}]

        def tracker(query, **kwargs):
            return rows

        result, then_answer = research.search(
            tracker, {"arguments": json.dumps({"query": "durable", "then_answer": False})})
        self.assertFalse(then_answer)
        self.assertEqual(len(result["matches"]), 1)
        self.assertEqual(set(result["matches"][0]), {"id", "title", "description"})
        self.assertNotIn("status", result["matches"][0])


if __name__ == "__main__":
    unittest.main()
