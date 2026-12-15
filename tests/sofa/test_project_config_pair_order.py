"""c2: the ledger-without-binding mirror refusal is raised before the interview.

A ledger pool holds the operator's approved spending authority, so `sofa init`
must refuse a ledger-without-binding project before it asks any question: the
refusal is not something the operator should be able to answer prompts past.
"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class PairPreconditionOrderTest(unittest.TestCase):
    def test_ledger_without_binding_refuses_before_prompts(self):
        """c2 mirror-refusal-before-prompts: with `.sofa/ledger.db` present and
        the state_dir `operator.json` absent, `initialize_config(repo, "sofa")`
        raises the mirror refusal before the workflow prompt and before any
        gateway/model/owner/budget prompt: no prompt is seen and no
        project.json or operator.json is written. Wrong change caught: the
        refusal left after the interview (or dropped), so the operator answers
        the full gateway/model/owner/budget sequence before the mirror fires.
        Red until the refusal is hoisted above the interview."""
        from diwan import Ledger

        from sofa.project_config import (DEFAULT_CLASSIFIER, DEFAULT_IMPLEMENTER,
                                         DEFAULT_VERIFIER, initialize_config,
                                         ledger_path, state_dir)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, home = root / "repo", root / "home"
            repo.mkdir()
            home.mkdir()
            with mock.patch.dict("os.environ", {"HOME": str(home),
                                                "XDG_STATE_HOME": str(home / "state")}):
                private = state_dir(repo)
                (repo / ".sofa").mkdir(mode=0o700)
                Ledger.create(ledger_path(repo), 20.0, 25.0)
                seen = []

                def record(label, default):
                    seen.append(label)
                    return str(default)

                inventory = {DEFAULT_IMPLEMENTER: {}, DEFAULT_VERIFIER: {},
                             DEFAULT_CLASSIFIER: {}}
                with mock.patch("sofa.project_config.shutil.which",
                                return_value="/usr/bin/opencode"), \
                        mock.patch("sofa.project_config.model_inventory",
                                   return_value=inventory), \
                        mock.patch("sofa.project_config.prompt",
                                   side_effect=record):
                    with contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(ValueError,
                                                    "operator binding is missing") as ctx:
                            initialize_config(repo, "sofa")
                self.assertEqual(seen, [],
                                 f"the interview ran before the mirror refusal: {seen}")
                self.assertEqual(str(ctx.exception),
                                 "ledger exists but operator binding is missing; "
                                 "delete " + str(ledger_path(repo)) + " and rerun sofa init")
                self.assertFalse((private / "operator.json").exists())
                self.assertFalse((repo / ".sofa" / "project.json").exists())
                self.assertTrue(json.loads((repo / ".sofa" / "project.json").read_text())
                                if (repo / ".sofa" / "project.json").exists() else True)


if __name__ == "__main__":
    unittest.main()
