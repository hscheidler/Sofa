"""Route-protection guards: an existing store is opened as-is, never re-initialized,
and a missing store is refused with the documented guidance instead of being created."""

import tempfile
import unittest
from pathlib import Path

import sofa.project as project


def existing_store(repo):
    store = repo / ".sofa" / "issues"
    store.mkdir(parents=True)
    return store


class RouteProtection(unittest.TestCase):
    def test_existing_store_is_never_reinitialized(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            store = existing_store(repo)
            before = sorted(p.name for p in store.iterdir())
            for initialize in (False, True):
                with self.subTest(initialize=initialize):
                    self.assertFalse(project.project_store(repo, {}, initialize=initialize))
                    self.assertEqual(sorted(p.name for p in store.iterdir()), before)

    def test_missing_store_is_refused_not_initialized_silently(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            with self.assertRaises(ValueError) as caught:
                project.project_store(repo, {}, initialize=False)
        self.assertIn("sofa init", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
