"""protect-tests guards for the shared git/repo fixture helper migration.

C1: module-level ``repo``/``git`` helpers exist and meet the documented bootstrap
contract (config user.email fixture@example.invalid, user.name Fixture,
commit.gpgsign false, files written and committed, ``(repo, rev-parse HEAD)``
returned, commit message ``fixture``).
C2: no per-test ``def git(*args)`` closure remains in tests/sofa/test_runner.py.
C5: the migrated classes keep every registered test method name, so the full
suite's pass set stays identical before and after the migration.

Red at base by design: the module-level helpers do not exist before the
implement step lands, so every case in this module fails against the unchanged
tree and passes on the candidate (differential guard proof).
"""

import inspect
import tempfile
import unittest
from pathlib import Path

import tests.sofa.test_runner as fixture_module


class FixtureHelperContractTests(unittest.TestCase):
    """Each case fails for the wrong change named in its guard entry."""

    def test_the_shared_repo_helper_bootstraps_a_committed_fixture(self):
        # C1: the helper exists and bootstraps the documented fixture. Wrong change:
        # a helper that drops a bootstrap step (no commit.gpgsign false, no commit,
        # no files written) or a git() wrapper that loses capture_output/text/check,
        # so migrated tests bootstrap a different fixture than the documented one.
        self.assertTrue(hasattr(fixture_module, "repo"),
                        "module-level repo(root, files, allow_empty) helper is absent: "
                        "the shared fixture helper did not land")
        self.assertTrue(hasattr(fixture_module, "git"),
                        "module-level git(repo, *args) helper is absent: "
                        "the shared fixture helper did not land")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, revision = fixture_module.repo(root, {"README.md": "fixture\n"})
            self.assertEqual(Path(repo), root / "repo")
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            self.assertEqual(fixture_module.git(repo, "rev-parse", "HEAD"), revision)
            self.assertEqual(fixture_module.git(repo, "config", "user.email"),
                             "fixture@example.invalid")
            self.assertEqual(fixture_module.git(repo, "config", "user.name"), "Fixture")
            self.assertEqual(fixture_module.git(repo, "config", "commit.gpgsign"), "false")
            self.assertEqual(fixture_module.git(repo, "status", "--porcelain"), "")
            self.assertEqual((root / "repo" / "README.md").read_text(encoding="utf-8"),
                             "fixture\n")
            self.assertEqual(fixture_module.git(repo, "log", "-1", "--format=%s"), "fixture")

    def test_the_shared_repo_helper_accepts_an_allow_empty_bootstrap(self):
        # C1 boundary: allow_empty=True commits an empty tree instead of failing, so
        # the migrated empty-listing fixture keeps working. Wrong change: the helper
        # loses the --allow-empty commit branch and the empty bootstrap raises.
        self.assertTrue(hasattr(fixture_module, "repo"),
                        "module-level repo(root, files, allow_empty) helper is absent: "
                        "the shared fixture helper did not land")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, revision = fixture_module.repo(root, {}, allow_empty=True)
            self.assertEqual(Path(repo), root / "repo")
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            self.assertEqual(fixture_module.git(repo, "log", "-1", "--format=%s"), "fixture")
            self.assertEqual(fixture_module.git(repo, "status", "--porcelain"), "")

    def test_no_per_test_git_closure_remains_in_the_migrated_module(self):
        # C2: zero nested `def git(*args)` closures remain (currently 8). Wrong change:
        # the helpers are added but some tests keep their own git closure, so the
        # migration is partial and the helper contract stops being exercised there.
        source = Path(fixture_module.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count("def git(*args" + ")"), 0,
                         "a per-test git closure remains: the migration must rewire "
                         "every test onto the shared module-level helper")

    def test_the_migrated_classes_keep_their_registered_case_names(self):
        # C5 / task invariant: the migrated classes keep every registered method name,
        # so the full unfiltered suite's pass set stays identical before and after.
        # Wrong change: a migrated test method is dropped or renamed during the move.
        expected = {
            fixture_module.WorktreeTests: {
                "test_empty_source_and_profile_source",
                "test_symlinked_source_file_is_refused",
            },
            fixture_module.SnapshotBranchTests: {
                "test_a_named_task_branch_is_carried_into_the_snapshot",
                "test_an_impl_branch_only_in_metadata_is_carried_into_the_refs",
                "test_an_impl_branch_without_an_origin_ref_fetches_nothing",
                "test_referenced_branches_keeps_the_origin_only_filter",
                "test_the_work_item_tracker_is_not_exposed_in_the_snapshot",
            },
            fixture_module.ProjectBriefTests: {
                "test_brief_lists_sorted_package_roots_before_the_skill_directories",
                "test_a_failing_git_call_returns_empty_text_without_raising",
                "test_an_empty_listing_returns_empty_text",
                "test_a_small_cap_keeps_lines_within_cap_bytes_and_marks_the_cut",
            },
        }
        for cls, names in expected.items():
            with self.subTest(cls=cls.__name__):
                present = {name for name in dir(cls) if name.startswith("test_")}
                self.assertTrue(names <= present,
                                f"{cls.__name__} lost a registered case: "
                                f"{sorted(names - present)}")
        # The bootstrap helper keeps the allow_empty parameter the migrated
        # ProjectBriefTests._repo delegates with.
        self.assertTrue(hasattr(fixture_module, "repo"),
                        "module-level repo helper is absent: the shared fixture helper "
                        "did not land")
        self.assertIn("allow_empty", inspect.signature(fixture_module.repo).parameters)


if __name__ == "__main__":
    unittest.main()
