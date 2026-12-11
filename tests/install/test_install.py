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
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = _ROOT
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import install as installer  # noqa: E402
import install  # noqa: E402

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
    for name in installer.SOFA_MODULES:
        _write(src / "sofa" / name, b"MODULE\n")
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
                sorted(installer.SOFA_MODULES),
            )
            self.assertEqual((lib / "sofa" / "__init__.py").read_bytes(), b"MODULE\n")
            self.assertEqual((lib / "sofa" / "__init__.py").stat().st_mode & 0o777, 0o644)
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


class InstallTests(unittest.TestCase):
    def test_declared_modules_match_the_tree(self):
        packaged = install.package_files(REPO_ROOT)
        expected = {path.relative_to(REPO_ROOT) for path in (REPO_ROOT / 'sofa').rglob('*.py')}
        self.assertEqual({destination for _source, destination in packaged}, expected)
        self.assertEqual(
            [destination for _source, destination in packaged],
            [Path('sofa') / name for name in install.SOFA_MODULES],
        )

    def test_undeclared_module_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            shutil.copytree(REPO_ROOT / 'sofa', source / 'sofa')
            (source / 'sofa' / 'extra.py').write_text('# extra', encoding='utf-8')
            inner = source / 'sofa' / 'inner'
            inner.mkdir()
            (inner / '__init__.py').write_text('', encoding='utf-8')
            (inner / 'mod.py').write_text('', encoding='utf-8')

            with self.assertRaises(ValueError) as raised:
                install.package_files(source)

        message = str(raised.exception)
        self.assertIn('extra.py', message)
        self.assertIn('inner/__init__.py', message)
        self.assertIn('inner/mod.py', message)
        self.assertIsInstance(install.package_files(REPO_ROOT), list)

    def test_install_uses_package_files_for_sofa_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            (source / 'sofa').mkdir(parents=True)
            (source / 'sofa' / 'sentinel.py').write_text('sentinel bytes', encoding='utf-8')
            (source / 'sofa' / 'extra.py').write_text('undeclared', encoding='utf-8')
            blurbs = source / 'Common Activity Blurbs'
            blurbs.mkdir()
            for name in ('hand-over', 'retrospective'):
                (blurbs / (name + '.md')).write_text('', encoding='utf-8')
            (source / 'defaults').mkdir()
            for name in ('static.json', 'planner-timing.json'):
                (source / 'defaults' / name).write_text('{}', encoding='utf-8')
            (source / 'gateway').mkdir()
            (source / 'gateway' / 'strata.yaml').write_text('', encoding='utf-8')
            (source / 'bin').mkdir()
            (source / 'bin' / 'sofa').write_text('#!/bin/sh\n', encoding='utf-8')

            destination = Path('sofa') / 'sentinel.py'
            sentinel = [(source / destination, destination)]
            prefix = root / 'prefix'
            with mock.patch.object(install, 'package_files', return_value=sentinel) as packaged:
                with mock.patch.object(install, 'metadata') as metadata_module:
                    metadata_module.distribution.return_value.files = None
                    install.install(source, prefix)

            packaged.assert_called_once_with(source)
            installed = prefix / 'libexec/sofa' / destination
            self.assertEqual(installed.read_text(encoding='utf-8'), 'sentinel bytes')
            self.assertEqual(installed.stat().st_mode & 0o777, 0o644)
            self.assertFalse((prefix / 'libexec/sofa/sofa/extra.py').exists())


    def test_missing_declared_module_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            shutil.copytree(REPO_ROOT / 'sofa', source / 'sofa')
            missing = install.SOFA_MODULES[-1]
            (source / 'sofa' / missing).unlink()

            with self.assertRaises(ValueError) as raised:
                install.package_files(source)

        self.assertIn(missing, str(raised.exception))

    def test_missing_pyyaml_metadata_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            prefix = root / "prefix"
            missing_yaml = str(source / "missing" / "__init__.py")
            with mock.patch.object(install, "package_files", return_value=[]):
                with mock.patch.object(install.metadata, "distribution") as distribution:
                    distribution.return_value.files = None
                    with mock.patch.object(install.yaml, "__file__", missing_yaml):
                        with self.assertRaisesRegex(ValueError, "PyYAML"):
                            install.install(source, prefix)

                    distribution.side_effect = install.metadata.PackageNotFoundError("PyYAML")
                    with mock.patch.object(install.yaml, "__file__", missing_yaml):
                        with self.assertRaisesRegex(ValueError, "PyYAML"):
                            install.install(source, prefix)

    def test_vendored_set_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            install.install(REPO_ROOT, prefix)

            yaml_dir = Path(getattr(install.yaml, "__file__")).parent
            expected = {path.name: path.read_bytes() for path in yaml_dir.glob("*.py")}
            installed = prefix / "libexec/sofa/yaml"
            actual = {path.name: path.read_bytes() for path in installed.glob("*.py")}
            self.assertEqual(actual, expected)
            self.assertTrue((installed / "__init__.py").exists())

            libexec = prefix / "libexec/sofa"
            self.assertTrue(any(
                path.name == "METADATA" and any(part.endswith(".dist-info") for part in path.parts)
                for path in libexec.rglob("METADATA")
            ))
            self.assertTrue(any(
                "license" in path.name.lower()
                and any(part.endswith(".dist-info") for part in path.parts)
                for path in libexec.rglob("*")
                if path.is_file()
            ))

            result = subprocess.run(
                [sys.executable, "-I", "-c",
                 "import sys; sys.path[:0] = [sys.argv[1]]; import yaml",
                 str(libexec)],
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_launcher_still_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            install.install(REPO_ROOT, prefix)

            launcher = prefix / "bin/sofa"
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            launcher_bytes = launcher.read_bytes()
            self.assertTrue(launcher_bytes.startswith(b"#!"))
            self.assertNotIn(b"\r\n", launcher_bytes)

            result = subprocess.run(
                [str(launcher), "--help"], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = (result.stdout + result.stderr).lower()
            self.assertTrue("usage" in output or "help" in output, output)

    def test_missing_pyyaml_import_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            prefix = root / "prefix"
            with mock.patch.object(install, "package_files", return_value=[]):
                with mock.patch.object(install.metadata, "distribution") as distribution:
                    distribution.return_value.files = None
                    with mock.patch.object(install, "yaml", None):
                        with self.assertRaisesRegex(ValueError, "PyYAML"):
                            install.install(source, prefix)

    def test_installed_launcher_normalises_crlf_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            blurbs = source / 'Common Activity Blurbs'
            blurbs.mkdir(parents=True)
            for name in ('hand-over', 'retrospective'):
                (blurbs / (name + '.md')).write_text('', encoding='utf-8')
            (source / 'defaults').mkdir()
            for name in ('static.json', 'planner-timing.json'):
                (source / 'defaults' / name).write_text('{}', encoding='utf-8')
            (source / 'gateway').mkdir()
            (source / 'gateway' / 'strata.yaml').write_text('', encoding='utf-8')
            (source / 'bin').mkdir()
            crlf = (REPO_ROOT / 'bin' / 'sofa').read_bytes().replace(b'\n', b'\r\n')
            self.assertIn(b'\r\n', crlf)
            (source / 'bin' / 'sofa').write_bytes(crlf)
            prefix = root / 'prefix'
            with mock.patch.object(install, 'package_files', return_value=[]):
                with mock.patch.object(install, 'metadata') as metadata_module:
                    metadata_module.distribution.return_value.files = None
                    install.install(source, prefix)
            installed = prefix / 'bin' / 'sofa'
            self.assertEqual(installed.stat().st_mode & 0o777, 0o755)
            data = installed.read_bytes()
            self.assertTrue(data.startswith(b'#!'))
            self.assertNotIn(b'\r\n', data)
            self.assertIn(b'sys.path.insert(0,', data)

    def test_documented_install_contract_is_pinned(self):
        readme = (REPO_ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('python3 install.py --prefix "$HOME/devtools"', readme)
        self.assertEqual(
            (REPO_ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines()[0],
            'PyYAML>=6.0.2,<7')
        self.assertIn('default=Path.home() / "devtools"',
                      (REPO_ROOT / 'install.py').read_text(encoding='utf-8'))
        launcher = (REPO_ROOT / 'bin' / 'sofa').read_text(encoding='utf-8')
        self.assertIn('sys.path.insert(0,', launcher)
        self.assertIn('libexec', launcher)
        controller = (REPO_ROOT / 'tests' / 'controller_conformance.py').read_text(encoding='utf-8')
        self.assertIn(
            'subprocess.run([sys.executable, SOURCE/"install.py", "--prefix", prefix], check=True)',
            controller)
        planner = (REPO_ROOT / 'tests' / 'project_planner_conformance.py').read_text(encoding='utf-8')
        self.assertIn(
            'run(sys.executable, Path(__file__).resolve().parents[2]'
            '/"install.py", "--prefix", prefix)',
            planner)
        self.assertIn(
            'subprocess.run([sys.executable, source/"install.py", "--prefix", prefix], check=True)',
            planner)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(os.environ, HOME=str(home))
            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / 'install.py')],
                env=env, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = home / 'devtools' / 'bin' / 'sofa'
            self.assertTrue(installed.exists(), result.stdout + result.stderr)
            self.assertEqual(installed.stat().st_mode & 0o777, 0o755)

    def test_install_py_passes_pinned_ruff(self):
        result = subprocess.run(
            [sys.executable, '-m', 'ruff', 'check', 'install.py'],
            cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
