"""Run in Linux with Beads 1.3.4 and Dolt on PATH. Does not touch the Chufu checkout."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class ProjectInit(unittest.TestCase):
    def test_init_is_project_local_and_only_explicit_chufu_intake_reads_todo(self):
        cli = Path(__file__).resolve().parents[1]/"bin"/"sofa"
        with tempfile.TemporaryDirectory(prefix="sofa-project-") as tmp:
            root = Path(tmp)
            home, repo = root/"home", root/"project with spaces"
            home.mkdir()
            repo.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home/".config"), "DO_NOT_TRACK": "1"}
            def run(*args, cwd=repo, check=True):
                return subprocess.run(args, cwd=cwd, env=env, check=check, capture_output=True, text=True, timeout=120)
            def sofa(action, check=True):
                return run(cli, action, repo, cwd=root, check=check)
            self.assertNotEqual(sofa("init", check=False).returncode, 0)
            self.assertFalse((repo/".beads").exists())
            run("git", "init", "-q")
            run("git", "config", "user.name", "Test")
            run("git", "config", "user.email", "test@invalid")
            run("git", "commit", "--allow-empty", "-qm", "base")
            head = run("git", "rev-parse", "HEAD").stdout
            (repo/"wip").write_text("retain staged user work")
            run("git", "add", "wip")
            index = run("git", "write-tree").stdout
            try:
                self.assertIn("Initialized", sofa("init").stdout)  # No TODO exists.
                (repo/"TODO.md").write_bytes(b"\xff")  # Not even decodable; init must still work.
                self.assertIn("Reused", sofa("init").stdout)
                self.assertEqual(run("git", "rev-parse", "HEAD").stdout, head)
                self.assertEqual(run("git", "write-tree").stdout, index)
                self.assertFalse(json.loads(run("bd", "--sandbox", "list", "--all", "--json").stdout))
                (repo/"TODO.md").write_text("# Backlog\n- First\n- Second\n")
                first = sofa("import-chufu-todo")
                self.assertEqual(json.loads(first.stdout), {"entries": 2, "created": 2, "reused": 0})
                run("bd", "--sandbox", "dolt", "stop")
                sofa("init")
                self.assertEqual(json.loads(sofa("import-chufu-todo").stdout), {"entries": 2, "created": 0, "reused": 2})
                self.assertEqual(len(json.loads(run("bd", "--sandbox", "list", "--all", "--json").stdout)), 2)
            finally:
                if (repo/".beads"/"metadata.json").is_file():
                    run("bd", "--sandbox", "dolt", "stop")


if __name__ == "__main__":
    unittest.main()
