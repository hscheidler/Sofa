"""Regression guards for full test-tree loading (criterion C3)."""

import unittest


class SuiteLoadGuard(unittest.TestCase):
    def test_the_full_test_tree_collects_without_load_errors(self):
        # Criterion C3: the full unfiltered unittest command must load every
        # test module; a module that fails to import appears as a
        # unittest.loader._FailedTest placeholder and must turn this red.
        suite = unittest.defaultTestLoader.discover(
            "tests", pattern="test_*.py", top_level_dir="."
        )
        failures = [
            name for name in self._ids(suite)
            if name.startswith("unittest.loader._FailedTest")
        ]
        self.assertEqual(failures, [])

    def test_the_worker_git_sensor_collects(self):
        # Criterion C3: the NUL-byte sensor is collected as its own case, not
        # as a failed import placeholder.
        suite = unittest.defaultTestLoader.loadTestsFromName(
            "tests.sofa.test_worker_git_null_byte.WorkerGitNullByteReproduction."
            "test_null_byte_value_error_from_spawn_becomes_refused_naming_args0"
        )
        self.assertEqual(
            list(self._ids(suite)),
            [
                "tests.sofa.test_worker_git_null_byte.WorkerGitNullByteReproduction."
                "test_null_byte_value_error_from_spawn_becomes_refused_naming_args0"
            ],
        )

    @staticmethod
    def _ids(item):
        for test in item:
            if isinstance(test, unittest.TestSuite):
                yield from SuiteLoadGuard._ids(test)
            else:
                yield test.id()


if __name__ == "__main__":
    unittest.main()
