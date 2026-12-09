"""Acceptance tests for install.py:install.

ExistingArtifactsTest carries criterion C8-existing-artifacts-regression and
was added by the protect-tests step of task
sofa-eaeffda7691d058ee49f227bf24efeab: it pins the outputs install() produces
today and must not be edited, skipped or deleted by later tasks. The C1-C7
link checks (exact symlink targets, newest-version selection, idempotent
re-run, stale-link repair, regular-file preservation, absent-tools skip,
bd/dolt-only linking) are appended by the implement step of this task; they
must fail for the missing-link reason until the linking change lands, and the
C8 tests below stay untouched.
"""

import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import install as installer  # noqa: E402

CONFIG_NAMES = {
    "process.mvp.yaml",
    "process.sofa.yaml",
    "estimate-bands.yaml",
    "priority.yaml",
    "risk.yaml",
    "severity.yaml",
}


def _write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def _source(root):
    """Build a synthetic installer source tree under root and return it."""
    src = root / "source"
    _write(src / "sofa" / "__init__.py", b"SOFA\n")
    _write(src / "sofa" / "cli.py", b"CLI\n")
    _write(src / "sofa" / "data.txt", b"not python\n")
    for name in sorted(CONFIG_NAMES):
        _write(src / "Project Configuration" / name, (name + "\n").encode())
    _write(src / "Project Configuration" / "decoy.yaml", b"decoy\n")
    _write(src / "Process Skill Drafts" / "alpha" / "SKILL.md", b"alpha\n")
    _write(src / "Process Skill Drafts" / "alpha" / "notes.txt", b"notes\n")
    _write(src / "Process Skill Drafts" / "beta" / "SKILL.md", b"beta\n")
    _write(src / "Review Skill Drafts" / "gamma" / "SKILL.md", b"gamma\n")
    _write(src / "Smell Mapping Skill Drafts" / "delta" / "SKILL.md", b"delta\n")
    _write(src / "Common Activity Blurbs" / "hand-over.md", b"hand over\n")
    _write(src / "Common Activity Blurbs" / "retrospective.md", b"retro\n")
    _write(src / "Common Activity Blurbs" / "decoy.md", b"decoy\n")
    _write(src / "examples" / "a.json", b"{}\n")
    _write(src / "examples" / "b.json", b"[]\n")
    _write(src / "examples" / "decoy.txt", b"decoy\n")
    _write(src / "defaults" / "static.json", b"static\n")
    _write(src / "defaults" / "planner-timing.json", b"timing\n")
    _write(src / "gateway" / "strata.yaml", b"strata\n")
    _write(src / "bin" / "sofa", b'#!/bin/sh\r\nexec sofa "$@"\r\n', 0o755)
    return src


class ExistingArtifactsTest(unittest.TestCase):
    """C8-existing-artifacts-regression: install() behavior stays as today."""

    def test_c8_existing_artifacts_unchanged(self):
        import yaml

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            installer.install(src, prefix)

            lib = prefix / "libexec" / "sofa"
            self.assertEqual(
                sorted(p.name for p in (lib / "sofa").iterdir()),
                ["__init__.py", "cli.py"],
            )
            self.assertEqual((lib / "sofa" / "__init__.py").read_bytes(), b"SOFA\n")
            self.assertEqual((lib / "sofa" / "cli.py").read_bytes(), b"CLI\n")
            self.assertEqual((lib / "sofa" / "cli.py").stat().st_mode & 0o777, 0o644)
            self.assertFalse((lib / "sofa" / "data.txt").exists())
            self.assertEqual(
                (lib / "yaml" / "__init__.py").read_bytes(),
                Path(yaml.__file__).read_bytes(),
            )
            self.assertTrue(list(lib.glob("*.dist-info/METADATA")))

            share = prefix / "share" / "sofa"
            config = share / "config"
            self.assertEqual(
                sorted(p.name for p in config.iterdir()), sorted(CONFIG_NAMES)
            )
            self.assertEqual(
                (config / "process.mvp.yaml").read_bytes(), b"process.mvp.yaml\n"
            )
            skills = share / "skills"
            self.assertEqual(
                sorted(p.name for p in skills.iterdir()),
                ["alpha", "beta", "delta", "gamma"],
            )
            for name in ("alpha", "beta", "gamma", "delta"):
                self.assertEqual(
                    (skills / name / "SKILL.md").read_bytes(), (name + "\n").encode()
                )
            self.assertFalse((skills / "alpha" / "notes.txt").exists())
            activities = share / "activities"
            self.assertEqual(
                sorted(p.name for p in activities.iterdir()),
                ["hand-over.md", "retrospective.md"],
            )
            workflows = share / "workflows"
            self.assertEqual(
                sorted(p.name for p in workflows.iterdir()), ["a.json", "b.json"]
            )
            models = share / "models"
            self.assertEqual(
                sorted(p.name for p in models.iterdir()),
                ["planner-timing.json", "static.json"],
            )
            self.assertEqual((models / "static.json").read_bytes(), b"static\n")
            self.assertEqual(
                (models / "planner-timing.json").read_bytes(), b"timing\n"
            )
            self.assertEqual(
                (share / "gateway" / "strata.yaml").read_bytes(), b"strata\n"
            )
            launcher = prefix / "bin" / "sofa"
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            self.assertEqual(launcher.read_bytes(), b'#!/bin/sh\nexec sofa "$@"\n')

            installer.install(src, prefix)
            self.assertEqual(
                sorted(p.name for p in config.iterdir()), sorted(CONFIG_NAMES)
            )
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            self.assertEqual(launcher.read_bytes(), b'#!/bin/sh\nexec sofa "$@"\n')

    def test_c8_refuses_to_overwrite_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            sentinel = root / "sentinel.txt"
            sentinel.write_bytes(b"keep\n")
            target = prefix / "share" / "sofa" / "models" / "static.json"
            target.parent.mkdir(parents=True)
            target.symlink_to(sentinel)
            with self.assertRaises(ValueError) as ctx:
                installer.install(src, prefix)
            self.assertIn("refusing to overwrite symlink", str(ctx.exception))
            self.assertEqual(sentinel.read_bytes(), b"keep\n")


if __name__ == "__main__":
    unittest.main()
