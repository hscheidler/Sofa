"""Store commit knobs and the store commit/sync cadence.

Selection admits an optional 'store' object with only a 'commit' section, and the commit section holds
only the positive-integer knobs max_files (1..1000000) and max_minutes (1..1440); booleans are not ints.
Every refusal is a ValueError from the one validator in sofa.project_config that
sofa.store_commit.settings delegates to, so the refusal cases call settings and the acceptance case
calls selection directly: the two paths share the rules but not the call site.

The cadence tests pin that pending() feeds due(), save() commits only SCOPE paths and pushes, and sync()
reconciles only all-store ahead commits without losing a conflicted local commit.
"""

import json
import os
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from diwan import Refused
from sofa import project_config, store_commit

WORKFLOW = {"profile": "sofa"}
SUBJECT = 'Save the live work-item store'
SEED_EPOCH = 1_700_000_000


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


def git(repo, *args, env=None):
    return subprocess.run(
        ['git', '-C', str(repo), *args],
        check=True, capture_output=True, text=True, env=env,
    )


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


class StoreRepo(unittest.TestCase):
    """Working repo on main with a bare origin and one seeded commit."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='store-commit-guards-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / 'repo'
        self.origin = self.root / 'origin.git'
        self.repo.mkdir()
        self.origin.mkdir()
        git(self.origin, 'init', '--bare', '-q')
        git(self.origin, 'symbolic-ref', 'HEAD', 'refs/heads/main')
        git(self.repo, 'init', '-q')
        git(self.repo, 'symbolic-ref', 'HEAD', 'refs/heads/main')
        git(self.repo, 'config', 'user.name', 'Guard')
        git(self.repo, 'config', 'user.email', 'guard@example.com')
        (self.repo / 'src').mkdir()
        (self.repo / 'src' / 'code.py').write_text('CODE = 1\n')
        (self.repo / '.gitignore').write_text('.sofa/sofa-planning.lock\n')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'seed')
        git(self.repo, 'remote', 'add', 'origin', str(self.origin))
        git(self.repo, 'push', '-q', 'origin', 'main')

    def touch(self, repo, rel, text):
        path = Path(repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit_store_at(self, epoch, message='store'):
        env = dict(os.environ)
        env['GIT_AUTHOR_DATE'] = '@%d +0000' % epoch
        env['GIT_COMMITTER_DATE'] = '@%d +0000' % epoch
        git(self.repo, 'add', '-A', '--', '.sofa')
        git(self.repo, 'commit', '-q', '-m', message, env=env)

    def head(self, repo):
        return git(repo, 'rev-parse', 'HEAD').stdout.strip()

    def origin_main(self):
        return git(self.origin, 'rev-parse', 'refs/heads/main').stdout.strip()


class DueTests(StoreRepo):
    """C2: due() crosses only on pending work past a threshold."""

    def test_zero_pending_is_never_due(self):
        self.assertEqual(store_commit.pending(self.repo), 0)
        self.assertFalse(store_commit.due(self.repo, SEED_EPOCH))

    def test_pending_without_a_store_commit_is_due_immediately(self):
        self.assertIsNone(store_commit.last(self.repo))
        self.touch(self.repo, '.sofa/issues', 'first\n')
        self.assertEqual(store_commit.pending(self.repo), 1)
        self.assertTrue(store_commit.due(self.repo, SEED_EPOCH))

    def test_recent_small_pending_is_not_due(self):
        self.touch(self.repo, '.sofa/issues', 'a\n')
        self.commit_store_at(SEED_EPOCH, 'store a')
        self.assertEqual(store_commit.last(self.repo), SEED_EPOCH)
        self.touch(self.repo, '.sofa/memory', 'm\n')
        self.assertFalse(store_commit.due(self.repo, SEED_EPOCH + 600))

    def test_stale_pending_is_due_at_the_idle_budget(self):
        self.touch(self.repo, '.sofa/issues', 'a\n')
        self.commit_store_at(SEED_EPOCH, 'store a')
        self.touch(self.repo, '.sofa/history', 'h\n')
        self.assertFalse(store_commit.due(self.repo, SEED_EPOCH + 3600 - 1))
        self.assertTrue(store_commit.due(self.repo, SEED_EPOCH + 3600))

    def test_pending_at_max_files_is_due_despite_a_fresh_commit(self):
        self.touch(self.repo, '.sofa/issues', 'a\n')
        self.commit_store_at(SEED_EPOCH, 'store a')
        for number in range(100):
            self.touch(self.repo, '.sofa/issues-%03d' % number, 'x\n')
        self.assertEqual(store_commit.pending(self.repo), 100)
        self.assertTrue(store_commit.due(self.repo, SEED_EPOCH + 60))


class SaveTests(StoreRepo):
    """C3/C4: save() commits only pending store work and pushes it."""

    def test_save_commits_the_store_and_pushes_to_origin(self):
        self.touch(self.repo, '.sofa/issues', 'first item\n')
        result = store_commit.save(self.repo)
        self.assertIsNotNone(result)
        subject = git(self.repo, 'log', '-1', '--format=%s').stdout.strip()
        self.assertEqual(subject, SUBJECT)
        self.assertEqual(self.head(self.repo), self.origin_main())

    def test_no_empty_commit(self):
        before = self.head(self.repo)
        self.assertIsNone(store_commit.save(self.repo))
        self.assertEqual(self.head(self.repo), before)
        self.assertEqual(self.origin_main(), before)


class ScopeTests(StoreRepo):
    """C5: nothing outside SCOPE is counted or committed."""

    def test_a_code_tree_change_is_not_counted_or_committed(self):
        before = self.head(self.repo)
        self.touch(self.repo, 'src/code.py', 'CODE = 2\n')
        self.touch(self.repo, 'src/untracked.py', 'NEW = 1\n')
        self.assertEqual(store_commit.pending(self.repo), 0)
        self.assertIsNone(store_commit.save(self.repo))
        self.assertEqual(self.head(self.repo), before)
        self.assertEqual(self.origin_main(), before)

    def test_an_ignored_lock_change_is_not_counted_or_committed(self):
        before = self.head(self.repo)
        self.touch(self.repo, '.sofa/sofa-planning.lock', 'locked\n')
        self.assertEqual(store_commit.pending(self.repo), 0)
        self.assertIsNone(store_commit.save(self.repo))
        self.assertEqual(self.head(self.repo), before)


class SyncTests(StoreRepo):
    """Design invariant: sync() reconciles only all-store ahead commits."""

    def advance_origin(self, rel, text, message):
        other = self.root / 'other'
        git(self.root, 'clone', '-q', str(self.origin), 'other')
        git(other, 'config', 'user.name', 'Other')
        git(other, 'config', 'user.email', 'other@example.com')
        self.touch(other, rel, text)
        git(other, 'add', '-A')
        git(other, 'commit', '-q', '-m', message)
        git(other, 'push', '-q', 'origin', 'main')

    def test_sync_defers_when_an_ahead_commit_leaves_the_store_scope(self):
        self.touch(self.repo, '.sofa/issues', 'a\n')
        store_commit.save(self.repo)
        self.touch(self.repo, 'src/code.py', 'CODE = 2\n')
        git(self.repo, 'add', '-A', '--', 'src')
        git(self.repo, 'commit', '-q', '-m', 'code change')
        self.advance_origin('docs/other.md', 'origin note\n', 'origin note')
        local_head = self.head(self.repo)
        origin_head = self.origin_main()
        self.assertIn("outside", store_commit.sync(self.repo))
        self.assertEqual(self.head(self.repo), local_head)
        self.assertEqual(self.origin_main(), origin_head)

    def test_sync_keeps_the_local_commit_on_a_conflict(self):
        self.touch(self.repo, '.sofa/issues', 'base\n')
        store_commit.save(self.repo)
        self.advance_origin('.sofa/issues', 'origin line\n', 'origin store')
        self.touch(self.repo, '.sofa/issues', 'local line\n')
        git(self.repo, 'add', '-A', '--', '.sofa')
        git(self.repo, 'commit', '-q', '-m', 'local store')
        local_head = self.head(self.repo)
        self.assertIn("conflict", store_commit.sync(self.repo))
        self.assertEqual(self.head(self.repo), local_head)
        self.assertEqual(
            git(self.repo, 'show', 'HEAD:.sofa/issues').stdout, 'local line\n')

    def test_sync_refuses_a_failed_push_as_store_refusal(self):
        self.touch(self.repo, '.sofa/issues', 'first\n')
        self.origin.chmod(0o500)
        try:
            with self.assertRaises(Refused):
                store_commit.save(self.repo)
        finally:
            self.origin.chmod(0o700)
