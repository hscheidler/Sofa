"""Acceptance tests for install.py:install.

ExistingArtifactsTest carries criterion C8-existing-artifacts-regression and
was added by the protect-tests step of task
sofa-eaeffda7691d058ee49f227bf24efeab: it pins the outputs install() produces
today and must not be edited, skipped or deleted by later tasks. The C1-C7
link checks (exact symlink targets, newest-version selection, idempotent
re-run, stale-link repair, regular-file preservation, absent-tools skip,
bd/dolt-only linking) were added by the implement step of that task; they
failed for the missing-link reason before the linking change landed and are
green since. ExistingArtifactsTest runs install() against the invoking host's
HOME (no assertion inspects prefix/bin/bd or prefix/bin/dolt, and link_tools
skips an unresolvable home), while ToolLinkTest points HOME at a temporary
directory through _install().
"""

import contextlib
import io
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


TOOLS = Path(".sofa") / "tools"


def _tool(home, name, version):
    """Create <home>/.sofa/tools/<name>/<version>/<name> and return it."""
    binary = home / TOOLS / name / version / name
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_bytes(b"#!/bin/sh\n")
    binary.chmod(0o755)
    return binary


def _install(src, prefix, home):
    # install() locates the tool tree through HOME; keep the real one intact.
    import os
    from unittest import mock

    with mock.patch.dict(os.environ, {"HOME": str(home)}):
        installer.install(src, prefix)


class ToolLinkTest(unittest.TestCase):
    """C1-C7: install() links bd and dolt into <prefix>/bin.

    Every check below failed for the missing-link reason before the linking
    change landed: red then, green since. Each check reaches install() through
    _install(), so the tool tree is read from the temporary HOME.
    """

    def _setup(self, tmp):
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        return _source(root), root / "prefix", home

    def test_c1_links_exact_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            bd = _tool(home, "bd", "8.1.0")
            dolt = _tool(home, "dolt", "1.42.0")
            _install(src, prefix, home)
            for name, binary in (("bd", bd), ("dolt", dolt)):
                link = prefix / "bin" / name
                self.assertTrue(link.is_symlink(), f"{name} is not a symlink")
                self.assertEqual(link.resolve(), binary.resolve())

    def test_c2_newest_version_is_linked(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            _tool(home, "bd", "1.9.0")
            _tool(home, "bd", "1.2.0")
            newest = _tool(home, "bd", "1.10.0")
            _install(src, prefix, home)
            link = prefix / "bin" / "bd"
            self.assertTrue(link.is_symlink(), "bd is not a symlink")
            self.assertEqual(link.resolve(), newest.resolve())

    def test_c3_rerun_keeps_the_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            bd = _tool(home, "bd", "3.0.0")
            _install(src, prefix, home)
            link = prefix / "bin" / "bd"
            self.assertTrue(link.is_symlink(), "bd is not a symlink")
            self.assertEqual(link.resolve(), bd.resolve())
            _install(src, prefix, home)
            self.assertTrue(link.is_symlink(), "bd link lost on re-run")
            self.assertEqual(link.resolve(), bd.resolve())

    def test_c4_stale_link_is_repaired(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            old = _tool(home, "bd", "1.0.0")
            newest = _tool(home, "bd", "2.0.0")
            link = prefix / "bin" / "bd"
            link.parent.mkdir(parents=True)
            link.symlink_to(old)
            _install(src, prefix, home)
            self.assertTrue(link.is_symlink(), "bd link was not repaired")
            self.assertEqual(link.resolve(), newest.resolve())

    def test_c5_regular_file_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            _tool(home, "bd", "1.0.0")
            dolt = _tool(home, "dolt", "1.0.0")
            local = prefix / "bin" / "bd"
            local.parent.mkdir(parents=True)
            local.write_bytes(b"local bd\n")
            local.chmod(0o755)
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                _install(src, prefix, home)
            self.assertIn("exists and is not a symlink", stderr.getvalue())
            self.assertFalse(local.is_symlink(), "regular file replaced by a link")
            self.assertEqual(local.read_bytes(), b"local bd\n")
            dolt_link = prefix / "bin" / "dolt"
            self.assertTrue(dolt_link.is_symlink(), "dolt is not a symlink")
            self.assertEqual(dolt_link.resolve(), dolt.resolve())

    def test_c6_absent_tools_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            _install(src, prefix, home)
            self.assertTrue((prefix / "bin" / "sofa").is_file())
            bd_link = prefix / "bin" / "bd"
            self.assertFalse(bd_link.exists())
            self.assertFalse(bd_link.is_symlink())
            dolt_link = prefix / "bin" / "dolt"
            self.assertFalse(dolt_link.exists())
            self.assertFalse(dolt_link.is_symlink())
            bd = _tool(home, "bd", "1.0.0")
            _install(src, prefix, home)
            self.assertTrue(bd_link.is_symlink(), "bd is not a symlink")
            self.assertEqual(bd_link.resolve(), bd.resolve())

    def test_c7_only_bd_and_dolt_are_linked(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            bd = _tool(home, "bd", "1.0.0")
            dolt = _tool(home, "dolt", "1.0.0")
            _tool(home, "jq", "1.7.1")
            _install(src, prefix, home)
            for name, binary in (("bd", bd), ("dolt", dolt)):
                link = prefix / "bin" / name
                self.assertTrue(link.is_symlink(), f"{name} is not a symlink")
                self.assertEqual(link.resolve(), binary.resolve())
            other = prefix / "bin" / "jq"
            self.assertFalse(other.exists())
            self.assertFalse(other.is_symlink())


class ToolLinkDegradationTest(unittest.TestCase):
    """C9-C10: a tool-tree problem degrades to a skip, never an aborted install.

    These pin the two branches of link_tools(): an unresolvable home and an
    unreadable tool tree. Both leave the core install written and say why on
    stderr; before these cases existed nothing in the suite executed either
    branch, so a future edit could restore the abort without a failing test.
    Every assertion below is on install()'s own outputs; the protected
    ExistingArtifactsTest and the C1-C7 cases are untouched.
    """

    def _setup(self, tmp):
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        return _source(root), root / "prefix", home

    def test_c9_unresolvable_home_still_installs(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, _ = self._setup(tmp)
            stderr = io.StringIO()
            with mock.patch.object(Path, "home", side_effect=RuntimeError("none")):
                with contextlib.redirect_stderr(stderr):
                    installer.install(src, prefix)
            self.assertTrue((prefix / "bin" / "sofa").is_file())
            self.assertFalse((prefix / "bin" / "bd").exists())
            self.assertFalse((prefix / "bin" / "dolt").exists())
            self.assertIn("no usable tool root", stderr.getvalue())

    def test_c10_unreadable_tool_tree_still_installs(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            _tool(home, "bd", "1.0.0")
            plain_iterdir = Path.iterdir

            def guarded_iterdir(directory):
                if directory.name == "bd":
                    raise PermissionError("tool tree unreadable")
                return plain_iterdir(directory)

            stderr = io.StringIO()
            with mock.patch.object(Path, "iterdir", guarded_iterdir):
                with contextlib.redirect_stderr(stderr):
                    _install(src, prefix, home)
            self.assertTrue((prefix / "bin" / "sofa").is_file())
            self.assertFalse((prefix / "bin" / "bd").exists())
            self.assertIn("tool tree unreadable", stderr.getvalue())


class ToolLinkRobustnessTest(unittest.TestCase):
    """A looping link and a relative home still leave a working install.

    The looping-symlink case pins that the link pre-check cannot abort
    install() after the core outputs are written: an entry that cannot be
    resolved names the wrong version, so it is repointed at the newest one
    exactly as C4 repoints a stale link. The relative-home case pins that the
    link written for an explicit home is usable from any working directory.
    """

    def _setup(self, tmp):
        root = Path(tmp)
        home = root / "home"
        home.mkdir()
        return _source(root), root / "prefix", home

    def test_looping_symlink_is_repaired(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            bd = _tool(home, "bd", "1.0.0")
            dolt = _tool(home, "dolt", "1.0.0")
            loop = prefix / "bin" / "bd"
            loop.parent.mkdir(parents=True)
            loop.symlink_to(loop)
            _install(src, prefix, home)
            self.assertTrue((prefix / "bin" / "sofa").is_file())
            self.assertTrue(loop.is_symlink(), "bd link was not repaired")
            self.assertEqual(loop.resolve(), bd.resolve())
            dolt_link = prefix / "bin" / "dolt"
            self.assertTrue(dolt_link.is_symlink(), "dolt is not a symlink")
            self.assertEqual(dolt_link.resolve(), dolt.resolve())

    def test_relative_home_yields_absolute_link(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            src, prefix, home = self._setup(tmp)
            bd = _tool(home, "bd", "1.0.0")
            cwd = os.getcwd()
            os.chdir(home)
            try:
                installer.install(src, prefix, home=".")
            finally:
                os.chdir(cwd)
            link = prefix / "bin" / "bd"
            self.assertTrue(link.is_symlink(), "bd is not a symlink")
            self.assertEqual(link.resolve(), bd.resolve())


if __name__ == "__main__":
    unittest.main()
