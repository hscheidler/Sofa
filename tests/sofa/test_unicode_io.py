"""Guards for the UTF-8 stream contract (c5, c6, c8).

Subprocess cases run the real ``sofa.project.main()`` in a child whose
PYTHONIOENCODING is cp1252. main() reconfigures stdin to strict UTF-8 and
stdout/stderr to UTF-8 with replacement before parsing, so a cp1252 child reads
UTF-8 bytes from stdin byte-equal, prints non-ASCII text without a
UnicodeEncodeError, and refuses invalid stdin bytes through the named
``_read_stdin`` ValueError. ``GuardTests`` pins the unchanged ``--body-file``
read: it stays an explicit utf-8 read (project.py:198) even while the streams
are reconfigured. ``InvalidStdinTests`` pins the refusal, and ``ReadStdinTests``
pins the decode-failure conversion in process.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[2]

# The child patches the configuration seams exactly like
# tests/sofa/test_project_file.py does, so a bare temporary directory stands in
# for a configured project while main() runs for real: argparse dispatch, the
# stdin/body read, the store write and every print site.
CHILD = """\
import contextlib
import sys
from pathlib import Path
from unittest.mock import patch

from sofa import project
from sofa.storage import Store

repo = Path.cwd()
(repo / ".sofa" / "issues").mkdir(parents=True, exist_ok=True)
store = Store(repo)


@contextlib.contextmanager
def fake_serving(_repo, _env):
    yield store


patches = [
    patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)),
    patch("sofa.profile.load_profile",
          return_value=({"source": {"path": "internal"}, "project": "pr\\xf6jekt"}, None)),
    patch("sofa.project_config.ledger_path", return_value=repo / "ledger.db"),
    patch("sofa.project_config.state_dir", return_value=repo / ".sofa"),
    patch("sofa.project.command", return_value="deadbeef"),
    patch("sofa.project.project_root", return_value=repo),
    patch("sofa.project.serving", fake_serving),
]

sys.argv = ["sofa"] + sys.argv[1:]
with contextlib.ExitStack() as stack:
    for item in patches:
        stack.enter_context(item)
    sys.exit(project.main())
"""


def child_env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "cp1252"
    parts = [str(REPO_ROOT / "src")]
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


class StreamChildCase(unittest.TestCase):
    """Run the real CLI child inside a bare temporary project."""

    def run_child(self, *argv, stdin_bytes=b"", files=None):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        repo = Path(base.name)
        for name, data in (files or {}).items():
            (repo / name).write_bytes(data)
        proc = subprocess.run(
            [sys.executable, "-c", CHILD, *argv],
            input=stdin_bytes, cwd=repo, env=child_env(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return proc, repo


class StdinTests(StreamChildCase):
    """c5: UTF-8 bytes on stdin must survive a cp1252 child."""

    def test_file_reads_non_ascii_stdin_under_cp1252(self):
        body = "café héllo — wörld naïve"
        proc, repo = self.run_child("file", "--title", "stdin guard",
                                    stdin_bytes=(body + "\n").encode("utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        issues = sorted((repo / ".sofa" / "issues").glob("*.md"))
        self.assertEqual(len(issues), 1)
        self.assertIn(body.encode("utf-8"), issues[0].read_bytes())


class StdoutTests(StreamChildCase):
    """c6: non-ASCII output must not raise under a cp1252 child."""

    def test_file_and_report_print_non_ascii_under_cp1252(self):
        title = "stdout guard"
        filed, _ = self.run_child("file", "--title", title, "--description", "plain body")
        self.assertEqual(filed.returncode, 0, filed.stderr.decode("utf-8", "replace"))
        self.assertIn(title, filed.stdout.decode("utf-8"))
        report, _ = self.run_child("report")
        self.assertEqual(report.returncode, 0, report.stderr.decode("utf-8", "replace"))
        self.assertIn("pr\xf6jekt", report.stdout.decode("utf-8"))


class GuardTests(StreamChildCase):
    """c8: the --body-file read stays an explicit utf-8 read."""

    def test_body_file_still_reads_utf8(self):
        body = "café héllo — wörld naïve"
        proc, repo = self.run_child("file", "--title", "body-file guard",
                                    "--body-file", "body.txt",
                                    files={"body.txt": (body + "\n").encode("utf-8")})
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        issues = sorted((repo / ".sofa" / "issues").glob("*.md"))
        self.assertEqual(len(issues), 1)
        self.assertIn(body.encode("utf-8"), issues[0].read_bytes())


class InvalidStdinTests(StreamChildCase):
    """Invalid stdin is refused with the named message, never stored as U+FFFD."""

    def test_invalid_stdin_bytes_are_refused_not_replaced(self):
        proc, repo = self.run_child("file", "--title", "invalid stdin",
                                    stdin_bytes=b"caf\xe9 body\n")
        self.assertEqual(proc.returncode, 1)
        stderr = proc.stderr.decode("utf-8", "replace")
        self.assertIn("the issue body on stdin is not valid UTF-8", stderr)
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(list((repo / ".sofa" / "issues").glob("*.md")), [])


class ReadStdinTests(unittest.TestCase):
    """The _read_stdin wrapper converts a decode failure into the actionable ValueError."""

    def test_decode_failure_becomes_a_named_value_error(self):
        class InvalidStdin:
            def reconfigure(self, **_kwargs):
                raise OSError("cannot reconfigure")

            def read(self):
                raise UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid start byte")

        from sofa.project import _read_stdin  # local: absent at the protection base

        with patch.object(sys, "stdin", InvalidStdin()):
            with self.assertRaisesRegex(ValueError, "the issue body on stdin is not valid UTF-8"):
                _read_stdin()


if __name__ == "__main__":
    unittest.main()
