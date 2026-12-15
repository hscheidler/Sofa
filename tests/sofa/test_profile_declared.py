"""dc-2: profile_name(template) resolves the template's declared profile name.

Guard added by protect-tests before the helper exists. Pins: `profile` wins,
`planner` is the fallback, and a missing or empty name raises this module's
`ValueError` naming `profile` -- never a silent 'mvp' default. The implementing
step may not edit this file (protected set).
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from diwan import encode
from sofa.profile import digest, profile_name
from sofa.project_config import ledger_path, state_dir
from sofa.project_planner import bindings


class ProfileNameDeclaredTest(unittest.TestCase):
    def test_profile_key_is_returned(self):
        self.assertEqual(profile_name({"profile": "mvp"}), "mvp")

    def test_planner_key_is_returned_when_no_profile_key(self):
        self.assertEqual(profile_name({"planner": "sofa"}), "sofa")

    def test_missing_name_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({})
        self.assertIn("profile", str(raised.exception))

    def test_empty_profile_key_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({"profile": ""})
        self.assertIn("profile", str(raised.exception))


class BindingsDeclaredResolvedTest(unittest.TestCase):
    """dc-3/dc-8: bindings() records declared/resolved, pins the stamp inputs."""

    def _fixture(self):
        repo = Path(tempfile.mkdtemp(prefix="sofa-bindings-"))
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        private = state_dir(repo)
        private.mkdir(parents=True, exist_ok=True)
        op = {"model": "test-model", "timeout": 600}
        (private / "operator.json").write_text(json.dumps(op), encoding="utf-8")
        ledger = ledger_path(repo)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch()
        cfg = {"models": {"planner": "operator-selected"}, "skills": {}}
        template = {"profile": "mvp", "processes": ["implement"]}
        return repo, cfg, template

    def test_declared_and_resolved_record_the_template_and_profile(self):
        repo, cfg, template = self._fixture()
        got = bindings(repo, cfg, template)
        self.assertEqual(len(got), 7, "bindings returns the 7-tuple (dc-3)")
        *_, declared, resolved = got
        self.assertEqual(declared, "mvp")
        self.assertEqual(declared, profile_name(template))
        self.assertEqual(resolved, "chufu")

    def test_stamp_is_digest_of_template_op_and_versions(self):
        repo, cfg, template = self._fixture()
        op, _p, _f, versions, stamp, _d, _r = bindings(repo, cfg, template)
        expected = digest(encode([template, op, versions]).encode())
        self.assertEqual(stamp, expected)


if __name__ == "__main__":
    unittest.main()
