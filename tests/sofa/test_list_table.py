"""`sofa list` renders the claimable table and falls back to bare issue ids.

Recorded fixture choice (per the task description): no installed shared
workflow resolves inside a temporary git repo, so the workflow-configured case
drives the in-process entry point `sofa.project.main` with
`controller.workflow` patched to a two-step dict and `tasklist.build_queue`
patched only for the table-shape and --count cases; the read-only table cases
let the real `tasklist.build_queue` run. The fallback cases and the real table
case drive the entry point as a subprocess; the table case injects a startup
hook that patches only the unresolvable `controller.workflow`, and every
snapshot is taken before the first invocation.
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

LABEL = "sofa:q-triage"
IMPLEMENT_LABEL = "sofa:q-implement"
STEPS = {
    "triage": {"type": "task", "labels": [LABEL], "excluded": [], "exclude": []},
    "implement": {"type": "task", "labels": [IMPLEMENT_LABEL], "excluded": [], "exclude": []},
}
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
    from sofa.storage import Store
    repo = Path(tmp)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".sofa" / "issues").mkdir(parents=True)
    # Seed through the Store API so the fixture carries the full state schema a
    # real build_queue reads; a hand-written master/state pair is only good for
    # the bare-id fallback and raises KeyError on the table path.
    Store(repo).create(title="A", description="body", issue_type="task",
                        labels=[LABEL], metadata={})
    return repo


def _task_id(repo):
    from sofa.storage import Store
    return Store(repo).records()[0]["id"]


def _issues_bytes(repo):
    return {str(path.relative_to(repo)): path.read_bytes()
            for path in sorted((repo / ".sofa" / "issues").rglob("*")) if path.is_file()}


def _run_stubbed(tmp, *args, cwd):
    """Run the CLI with only the unresolvable workflow resolution patched."""
    hook = Path(tmp) / "_workflow_stub"
    hook.mkdir(exist_ok=True)
    (hook / "sitecustomize.py").write_text(
        "import warnings\n"
        "warnings.filterwarnings('ignore', message='.*found in sys.modules.*')\n"
        "from sofa import controller\n"
        "controller.workflow = lambda name, repo: " + repr(STEPS) + "\n",
        encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(hook) + os.pathsep + str(_SRC), COLUMNS="200")
    return subprocess.run([sys.executable, "-m", "sofa.project", *args],
                          capture_output=True, text=True, timeout=120, cwd=cwd, env=env)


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
            task_id = _task_id(repo)
            before = _issues_bytes(repo)
            probe = _run("list", str(repo), cwd=repo)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertEqual(before, _issues_bytes(repo), "sofa list must not write to the store")
            self.assertIn(NOTE, probe.stderr)
            self.assertIn(task_id, probe.stdout)
            self.assertNotIn(HEADER, probe.stdout)

    def test_table_path_reads_the_store_without_writing(self):
        from sofa import controller, project
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            before = _issues_bytes(repo)
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo)]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)):
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = project.main()
            self.assertEqual(code, 0, stderr.getvalue())
            self.assertIn(HEADER, stdout.getvalue())
            self.assertEqual(before, _issues_bytes(repo), "sofa list must not write to the store")

    def test_subprocess_table_path_matches_real_build_queue(self):
        from sofa import controller, tasklist
        from sofa.storage import Store
        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            Store(repo).create(title="Task B", description="body", issue_type="task",
                               labels=[LABEL], metadata={})
            before = _issues_bytes(repo)
            probe = _run_stubbed(tmp, "list", str(repo), cwd=repo)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertNotIn("Traceback", probe.stderr)
            expected = tasklist.build_queue(Store(repo), STEPS, 0)
            self.assertEqual(probe.stdout, tasklist.render_table(expected))
            claimable = set()
            for name in STEPS:
                claimable.update(task["id"] for task in controller.ready(repo, os.environ, STEPS, name))
            self.assertEqual({row["id"] for row in expected}, claimable)
            self.assertEqual(len(expected), len(claimable), expected)
            self.assertEqual(before, _issues_bytes(repo), "sofa list must not write to the store")

    def test_count_flag_caps_rows_and_reaches_build_queue(self):
        from sofa import controller, project, tasklist
        two = [dict(ROW), dict(ROW, id="s-t2", title="Second", issue_id="sofa-b")]
        seen = []

        def fake(store, steps, count=0):
            seen.append(count)
            return two[:count] if count > 0 else list(two)

        with tempfile.TemporaryDirectory() as tmp:
            repo = _store(tmp)
            (repo / ".sofa" / "project.json").write_text(PROJECT_JSON, encoding="utf-8")
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo), "--count", "1"]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)), \
                 mock.patch.object(tasklist, "build_queue", side_effect=fake) as queue:
                capped_out, capped_err = io.StringIO(), io.StringIO()
                with redirect_stdout(capped_out), redirect_stderr(capped_err):
                    capped = project.main()
            self.assertEqual(capped, 0, capped_err.getvalue())
            self.assertEqual(queue.call_args.args[2], 1)
            with mock.patch.object(sys, "argv", ["sofa", "list", str(repo)]), \
                 mock.patch.object(controller, "workflow", return_value=dict(STEPS)), \
                 mock.patch.object(tasklist, "build_queue", side_effect=fake) as queue:
                full_out, full_err = io.StringIO(), io.StringIO()
                with redirect_stdout(full_out), redirect_stderr(full_err):
                    full = project.main()
            self.assertEqual(full, 0, full_err.getvalue())
            self.assertEqual(queue.call_args.args[2], 0)
            self.assertEqual(seen, [1, 0])
            self.assertEqual(len(capped_out.getvalue().splitlines()), 3)
            self.assertEqual(len(full_out.getvalue().splitlines()), 4)

    def test_list_path_source_has_no_update_or_claim(self):
        source = (_SRC / "sofa" / "project.py").read_text(encoding="utf-8")
        start = source.index('if args.action == "list":')
        end = source.index('if args.action == "reconcile-prs":', start)
        list_path = source[start:end] + (_SRC / "sofa" / "tasklist.py").read_text(encoding="utf-8")
        self.assertNotIn(".update(", list_path)
        self.assertNotIn(".claim(", list_path)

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
            task_id = _task_id(repo)
            explicit = _run("list", str(repo), cwd=repo)
            self.assertEqual(explicit.returncode, 0, explicit.stderr)
            self.assertIn(task_id, explicit.stdout)
            self.assertNotIn("Traceback", explicit.stderr)
            self.assertIn(NOTE, explicit.stderr)
            defaulted = _run("list", cwd=repo)
            self.assertEqual(defaulted.returncode, 0, defaulted.stderr)
            self.assertIn(task_id, defaulted.stdout)
            self.assertNotIn("Traceback", defaulted.stderr)
            self.assertIn(NOTE, defaulted.stderr)
