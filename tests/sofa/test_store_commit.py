"""Store commit knobs: project.json 'store'.'commit' overrides the 100/60 defaults.

Selection admits an optional 'store' object with only a 'commit' section, and the commit section holds
only the positive-integer knobs max_files (1..1000000) and max_minutes (1..1440); booleans are not ints.
Every refusal is a ValueError from the one validator in sofa.project_config that
sofa.store_commit.settings delegates to, so the refusal cases call settings and the acceptance case
calls selection directly: the two paths share the rules but not the call site.
"""

import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from sofa import project_config, store_commit


WORKFLOW = {"profile": "sofa"}


def _commit_values(settings):
    """The (max_files, max_minutes) pair from settings' return, in the container it uses."""
    if isinstance(settings, dict):
        return settings["max_files"], settings["max_minutes"]
    if isinstance(settings, tuple):
        return settings[0], settings[1]
    return settings.max_files, settings.max_minutes


@contextmanager
def project(commit=None):
    """A project whose project.json holds the strict trio plus the given commit section."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / ".sofa").mkdir()
        cfg = {"workflow": "workflow.json", "skills": {}, "models": {}}
        if commit is not None:
            cfg["store"] = {"commit": commit}
        (repo / ".sofa" / "project.json").write_text(json.dumps(cfg))
        (repo / ".sofa" / "workflow.json").write_text(json.dumps(WORKFLOW))
        yield repo


class SettingsTests(unittest.TestCase):
    def test_absent_store_keeps_defaults_100_and_60(self):
        with project() as repo:
            self.assertEqual(_commit_values(store_commit.settings(repo)), (100, 60))

    def test_commit_overrides_are_honoured(self):
        with project({"max_files": 7, "max_minutes": 30}) as repo:
            self.assertEqual(_commit_values(store_commit.settings(repo)), (7, 30))

    def test_selection_accepts_store_and_keeps_the_strict_top_level_trio(self):
        with project({"max_files": 1, "max_minutes": 1}) as repo:
            cfg, _source, _shared = project_config.selection(repo)
            self.assertEqual(set(cfg) - {"store"}, {"workflow", "skills", "models"})
            self.assertEqual(cfg["store"], {"commit": {"max_files": 1, "max_minutes": 1}})

    def test_commit_bounds_are_inclusive(self):
        with project({"max_files": 1, "max_minutes": 1440}) as repo:
            self.assertEqual(_commit_values(store_commit.settings(repo)), (1, 1440))
        with project({"max_files": 1000000, "max_minutes": 1}) as repo:
            self.assertEqual(_commit_values(store_commit.settings(repo)), (1000000, 1))

    def test_unknown_store_key_is_refused(self):
        with project({"max_files": 10, "bogus": 1}) as repo:
            with self.assertRaises(ValueError):
                store_commit.settings(repo)
        with project(None) as repo:
            (repo / ".sofa" / "project.json").write_text(json.dumps(
                {"workflow": "workflow.json", "skills": {}, "models": {}, "store": {"commit": {}, "blob": 1}}))
            with self.assertRaises(ValueError):
                project_config.selection(repo)

    def test_non_int_and_out_of_bounds_commit_values_are_refused(self):
        for bad in (True, "7", 0, 1000001):
            with self.subTest(max_files=bad):
                with project({"max_files": bad}) as repo:
                    with self.assertRaises(ValueError):
                        store_commit.settings(repo)
        for bad in (False, "x", 0, 1441):
            with self.subTest(max_minutes=bad):
                with project({"max_minutes": bad}) as repo:
                    with self.assertRaises(ValueError):
                        store_commit.settings(repo)
