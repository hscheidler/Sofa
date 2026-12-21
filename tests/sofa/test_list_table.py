"""`sofa list` renders the claimable table and falls back to bare issue ids.

Recorded fixture choice (per the task description): no installed shared
workflow resolves inside a temporary git repo, so the workflow-configured case
drives the in-process entry point `sofa.project.main` with
`controller.workflow` patched to a two-step dict and `tasklist.build_queue`
patched to one known row; `render_table` itself stays real. The fallback and
read-only cases drive the entry point as a subprocess, primed once so store
construction settles before the compared run.
"""

import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

_SRC = Path(__file__).resolve().parents[2] / "src"

STEPS = {"triage": {}, "implement": {}}
ROW = {"id": "s-t1", "title": "Wire", "issue_id": "sofa-a", "issue_title": "A",
       "step": "implement", "type": "task", "priority": 1, "dependents": 0,
       "completion": 1, "created": "2026-01-01T00:00:00Z"}
HEADER = "taskid  title  priority  type  next step  dependents"
DASHES = "------  -----  --------  ----  ---------  ----------"
NOTE = "no workflow configured; listing issue ids"
PROJECT_JSON = """\
{
  "workflow": "sofa-native.json",
  "skills": {},
  "models": {
    "planner": "deepseek/deepseek-v4.1-flash-1017",
    "verifier": "z-ai/glm-5.3-flash",
    "providers": {
      "openrouter": [
        "deepseek/deepseek-v4.1-flash-1017",
        "z-ai/glm-5.3-flash"
      ]
    }
  }
}
"""


def _run(*args, cwd):
    return subprocess.run([sys.executable, "-m", "sofa.project", *args], capture_output=True,
                          text=True, timeout=120, cwd=cwd,
                          env=dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200"))


def _store(tmp):
    repo = Path(tmp)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    issues = repo / ".sofa" / "issues"
    issues.mkdir(parents=True)
    (issues / "sofa-a.md").write_text(
        "---\nid: sofa-a\ntitle: A\ntype: chore\nschema: 1\ncreated: 2026-01-01T00:00:00Z\n---\n\nbody\n",
        encoding="utf-8")
    (issues / "sofa-a.state.json").write_text('{"status": "open"}', encoding="utf-8")
    return repo


def _issues_bytes(repo):
    return {str(path.relative_to(repo)): path.read_bytes()
            for path in sorted((repo / ".sofa" / "issues").rglob("*")) if path.is_file()}


class ListTableTests(unittest.TestCase):
    def test_list_renders_the_claimable_table_for_a_resolved_workflow(self):
        from sofa import controller, project, tasklist
        from sofa.storage import Store
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo)]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)), \
                 mock.patch.object(tasklist, "build_queue", return_value=[dict(ROW)]) as queue:
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = project.main()
            self.assertEqual(code, 0, stderr.getvalue())
            lines = stdout.getvalue().splitlines()
            self.assertEqual(lines[0], HEADER)
            self.assertEqual(lines[1], DASHES)
            self.assertEqual(len(lines), 3, lines)
            position = -1
            for value in ("s-t1", "Wire", "1", "task", "implement", "0"):
                position = lines[2].find(value, position + 1)
                self.assertGreaterEqual(position, 0, lines[2])
            store_arg, steps_arg = queue.call_args.args[:2]
            self.assertIsInstance(store_arg, Store)
            self.assertEqual(steps_arg, STEPS)

    def test_fallback_lists_bare_ids_read_only_with_a_stderr_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            _run("list", str(repo), cwd=repo)  # prime store construction
            before = _issues_bytes(repo)
            probe = _run("list", str(repo), cwd=repo)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertEqual(before, _issues_bytes(repo), "sofa list must not write to the store")
            self.assertIn(NOTE, probe.stderr)
            self.assertIn("sofa-a", probe.stdout)
            self.assertNotIn(HEADER, probe.stdout)

    def test_table_path_reads_the_store_without_writing(self):
        from sofa import controller, project, tasklist
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            _run("list", str(repo), cwd=repo)  # prime store construction
            before = _issues_bytes(repo)
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo)]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)), \
                 mock.patch.object(tasklist, "build_queue", return_value=[dict(ROW)]):
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = project.main()
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertIn(HEADER, stdout.getvalue())
            self.assertEqual(before, _issues_bytes(repo), "sofa list must not write to the store")

    def test_table_row_carries_the_six_requested_columns(self):
        # C2: a data row is the six requested values in header order
        # `<taskid> <title> <priority> <type> <next step> <dependents>`, one
        # fixed-width terminal line, named columns right-aligned in their width.
        from sofa import controller, project, tasklist
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo)]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)), \
                 mock.patch.object(tasklist, "build_queue", return_value=[dict(ROW)]):
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = project.main()
        self.assertEqual(code, 0, stderr.getvalue())
        rows = stdout.getvalue().splitlines()[2:]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(re.split(r"\s{2,}", rows[0]),
                         ["s-t1", "Wire", "1", "task", "implement", "0"])
        self.assertEqual(len(rows[0]), len(HEADER))

    def test_protected_list_command_contract_survives_the_dispatch(self):
        # C10: the two protected invocations from
        # tests/sofa/test_project_list_command.py -- explicit project root and
        # the defaulted current directory -- must stay green on this dispatch:
        # exit 0, `sofa-a` on stdout, no Traceback. The stderr note is
        # head-only, so a revert to the protection base fails this case and
        # the C10 regression sensor stays provable; any dispatch change that
        # breaks the protected cases (nonzero exit, lost `sofa-a`, Traceback)
        # fails the same assertions here.
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            _run("list", str(repo), cwd=repo)  # prime store construction
            explicit = _run("list", str(repo), cwd=repo)
            self.assertEqual(explicit.returncode, 0, explicit.stderr)
            self.assertIn("sofa-a", explicit.stdout)
            self.assertNotIn("Traceback", explicit.stderr)
            self.assertIn(NOTE, explicit.stderr)
            defaulted = _run("list", cwd=repo)
            self.assertEqual(defaulted.returncode, 0, defaulted.stderr)
            self.assertIn("sofa-a", defaulted.stdout)
            self.assertNotIn("Traceback", defaulted.stderr)
            self.assertIn(NOTE, defaulted.stderr)
