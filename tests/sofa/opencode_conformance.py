"""Real, offline OpenCode v2.4.5 contract. From the Sofa repository root:

    python -B tests\\opencode_conformance.py D:\\Project\\b-tree

Uses only the running sandbox binary; neither its checkout nor Store is opened.
Linux can also run this module with unittest in a fresh `unshare -Urn` namespace.
"""

import http.server
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path


def in_sandbox(checkout):
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from sofa.sandbox import Sandbox

    # Send precisely the two source files, not the checkout or local environment.
    bootstrap = """
import json, pathlib, runpy, sys, tempfile
with tempfile.TemporaryDirectory(dir='.', prefix='.sofa-opencode-src-') as directory:
    root = pathlib.Path(directory).resolve()
    (root / 'sofa').mkdir()
    transport, test = json.load(sys.stdin)
    (root / 'sofa' / 'opencode.py').write_text(transport)
    entry = root / 'opencode_conformance.py'
    entry.write_text(test)
    sys.path.insert(0, str(root))
    runpy.run_path(str(entry), run_name='__main__')
"""
    args = Sandbox(checkout).command("unshare", "-Urn", "python3", "-I", "-B", "-c", bootstrap,
                                     cwd="/home/vscode/devtools")
    args.insert(2, "-i")  # docker exec: pass source over stdin rather than via a bind mount.
    sources = [(root / "sofa" / "opencode.py").read_text(encoding="utf-8"),
               Path(__file__).read_text(encoding="utf-8")]
    subprocess.run(args, input=json.dumps(sources).encode(), check=True)


ALIAS, CAP = "synthetic-model", 37
USAGE = {"prompt_tokens": 17, "completion_tokens": 8, "total_tokens": 25}
PROMPT = "-- Synthetic input only: return fixture text."
ANSWER = 'Fixture\n{"tokens":999999}'
ROUTE = "/test-capability/v1/chat/completions"


class Gateway(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, body))
        if (self.path != ROUTE or "Authorization" in self.headers or len(self.server.requests) != 1
                or body.get("max_completion_tokens") != CAP or body.get("model") != ALIAS
                or body.get("tools") or body.get("stream_options") != {"include_usage": True}
                or body.get("stream") is not True):
            self.send_error(403)
            return
        if self.server.case == "refused":
            self.send_error(403)
            return
        if self.server.case == "stall":
            self.connection.settimeout(15)
            try:
                if not self.connection.recv(1):
                    self.server.disconnected.set()
            except ConnectionResetError:
                self.server.disconnected.set()
            return
        meta = dict(id="chatcmpl-fixture", model=ALIAS, object="chat.completion.chunk", created=1)
        chunks = []

        def emit(delta, reason=None):
            chunks.append(dict(meta, choices=[dict(index=0, delta=delta, finish_reason=reason)]))

        emit({"role": "assistant"})
        if self.server.case == "tool":
            emit({"tool_calls": [{"index": 0, "id": "call_fixture", "type": "function", "function":
                  {"name": "not_a_sofa_tool", "arguments": "{}"}}]})
            emit({}, "tool_calls")
        else:
            emit({"content": "Fixture\n"})
            emit({"content": '{"tokens":999999}'})
            emit({}, "length" if self.server.case == "truncated" else "stop")
        chunks.append(dict(meta, choices=[], usage=USAGE))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in chunks:
            if "usage" in chunk:
                self.server.usage.append(chunk["usage"])
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


class Conformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Do not even start the CLI if the kernel would permit non-loopback
        # traffic. Use ioctl because the devcontainer need not have `ip`.
        import fcntl

        if socket.if_nameindex() != [(1, "lo")]:
            raise RuntimeError("run conformance in an isolated loopback-only network namespace")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            fcntl.ioctl(sock, 0x8914, struct.pack("16sh", b"lo", 0x49))
        cls.fixture = tempfile.TemporaryDirectory(dir=".", prefix=".sofa-opencode-fixture-")
        cls.addClassCleanup(cls.fixture.cleanup)
        root = Path(cls.fixture.name).resolve()
        cls.home, cls.cwd, repo = root / "home", root / "worktree", root / "synthetic-repo"
        repo.mkdir()
        env = {"HOME": str(root), "TMPDIR": str(root), "PATH": os.defpath, "GIT_CONFIG_NOSYSTEM": "1",
               "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1",
               "OPENCODE_CONFIG_PROJECT_DISABLE": "1", "OPENCODE_DISABLE_FREE_MODELS": "1",
               "OPENCODE_CONFIG_CONTENT": '{"permission":{"*":"deny"},"enabled_providers":[]}'}
        version = subprocess.check_output([shutil.which("opencode"), "--version"], text=True, env=env,
                                          cwd=root, timeout=15).strip()
        if version != "opencode v2.4.5":
            raise RuntimeError(f"expected opencode v2.4.5, found {version!r}")

        def git(*args):
            subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

        git("init", "-q")
        (repo / "AGENTS.md").write_text("must_not_leak_main_checkout")
        git("worktree", "add", "--orphan", "-b", "synthetic", str(cls.cwd))
        git("-C", str(cls.cwd), "sparse-checkout", "set", "--no-cone", "/TODO.md")
        (cls.cwd / "TODO.md").write_text("synthetic route fixture\n")
        if {entry.name for entry in cls.cwd.iterdir()} != {"TODO.md", ".git"}:
            raise RuntimeError("expected a synthetic sparse worktree")

    def setUp(self):
        self.gateway = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
        self.addCleanup(self.gateway.server_close)
        self.gateway.requests, self.gateway.usage = [], []
        self.gateway.disconnected = threading.Event()
        thread = threading.Thread(target=self.gateway.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.gateway.shutdown)

    def turn(self, case, timeout=25, base_url=None):
        from sofa.opencode import run_turn

        self.gateway.case = case
        return run_turn(cwd=self.cwd, home=self.home, session="ses_fixture_" + case, model=ALIAS,
                        base_url=base_url or f"http://127.0.0.1:{self.gateway.server_port}/test-capability/v1",
                        prompt=PROMPT, max_output_tokens=CAP, timeout=timeout)

    def test_meterable_single_capped_request(self):
        self.assertEqual(self.turn("answer"), ANSWER)
        [(path, body)] = self.gateway.requests
        self.assertEqual(path, ROUTE)
        self.assertEqual(body["messages"][-1]["role"], "user")
        self.assertIn(PROMPT, json.dumps(body["messages"][-1]["content"]))
        self.assertNotIn("must_not_leak_main_checkout", json.dumps(body))
        self.assertEqual(self.gateway.usage, [USAGE])

    def test_reject_tool_calls(self):
        with self.assertRaises(RuntimeError):
            self.turn("tool")
        self.assertEqual(len(self.gateway.requests), 2)  # v2.4.5 tries to follow up; gateway refuses.
        self.assertEqual(self.gateway.usage, [USAGE])

    def test_reject_truncated_answer(self):
        with self.assertRaises(RuntimeError):
            self.turn("truncated")
        self.assertEqual(len(self.gateway.requests), 2)
        self.assertEqual(self.gateway.usage, [USAGE])

    def test_refusal_is_not_assistant_text(self):
        with self.assertRaises(RuntimeError):
            self.turn("refused")
        self.assertEqual(len(self.gateway.requests), 1)
        self.assertEqual(self.gateway.usage, [])

    def test_timeout_disconnects_private_server(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.turn("stall", timeout=8)
        self.assertTrue(self.gateway.disconnected.wait(3), "standalone child kept its request alive")
        self.assertEqual(len(self.gateway.requests), 1)

    def test_reject_project_config_before_launch(self):
        project_config = self.cwd / "opencode.json"
        project_config.write_text("{}")
        self.addCleanup(project_config.unlink)
        with self.assertRaisesRegex(ValueError, "controlled worktree"):
            self.turn("project")
        self.assertFalse(self.gateway.requests)

    def test_reject_non_loopback_gateway(self):
        for url in ("http://127.0.0.1@elsewhere.invalid:8090/v1", "http://192.0.2.1:8090/v1"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "loopback"):
                self.turn("badroute", base_url=url)
        self.assertFalse(self.gateway.requests)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        in_sandbox(sys.argv[1])
    else:
        unittest.main(verbosity=2)
