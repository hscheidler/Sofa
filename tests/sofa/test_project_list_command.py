"""`sofa list` must run.

The usage-metavar task added a minimal `list` subparser with "no arguments beyond what the listing needs", so it
omitted the shared optional `project` argument that `main()` reads for every project-scoped command. `sofa list`
then crashed (`AttributeError: 'Namespace' object has no attribute 'project'`) and `sofa list .` was an argparse
error, while the only guard - which checked the usage *metavar* names `list` - stayed green. These cases drive
the real entry point as a subprocess: they fail on that tree and pass once `list` takes the project argument.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"


def _run(*args, cwd):
    return subprocess.run([sys.executable, "-m", "sofa.project", *args], capture_output=True, text=True,
                          timeout=120, cwd=cwd, env=dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200"))


class ListCommandTests(unittest.TestCase):
    def _store(self, tmp):
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        issues = repo / ".sofa" / "issues"
        issues.mkdir(parents=True)
        (issues / "sofa-a.md").write_text(
            "---\nid: sofa-a\ntitle: A\ntype: chore\nschema: 1\ncreated: 2026-01-01T00:00:00Z\n---\n\nbody\n",
            encoding="utf-8")
        (issues / "sofa-a.state.json").write_text('{"status": "open"}', encoding="utf-8")
        return repo

    def test_list_runs_with_an_explicit_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._store(tmp)
            probe = _run("list", str(repo), cwd=repo)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertIn("sofa-a", probe.stdout)

    def test_list_defaults_the_project_to_the_current_directory(self):
        # No argument must behave as `list .`, never an argparse error or an AttributeError traceback.
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._store(tmp)
            probe = _run("list", cwd=repo)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertIn("sofa-a", probe.stdout)
            self.assertNotIn("Traceback", probe.stderr)
