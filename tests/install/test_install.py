"""Acceptance tests for install.py:install.

ExistingArtifactsTest carries criterion C8-existing-artifacts-regression and
was added by the protect-tests step of task
sofa-eaeffda7691d058ee49f227bf24efeab: it pins the outputs install() produces
today and must not be edited, skipped or deleted by later tasks.
The bd/dolt link checks (C1-C7) were removed with link_tools() when the store
moved to ottoman; install() no longer links external tools.
"""

import inspect
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = _ROOT
for _entry in (str(_ROOT), str(_ROOT / "src"), str(_ROOT / "src" / "install")):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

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
    for name in ("__init__.py", "controller.py"):
        _write(src / "src" / "sofa" / name, b"MODULE\n")
    _write(src / "src" / "sofa" / "data.txt", b"not python\n")
    _write(src / "src" / "ottoman" / "__init__.py", b"MODULE\n")
    _write(src / "src" / "diwan" / "__init__.py", b"MODULE\n")
    for name in sorted(CONFIG_NAMES):
        _write(src / "config" / "process" / name, (name + "\n").encode())
    _write(src / "config" / "process" / "decoy.yaml", b"decoy\n")
    _write(src / "config" / "skills" / "process" / "alpha" / "SKILL.md", b"alpha\n")
    _write(src / "config" / "skills" / "process" / "alpha" / "notes.txt", b"notes\n")
    _write(src / "config" / "skills" / "process" / "beta" / "SKILL.md", b"beta\n")
    _write(src / "config" / "skills" / "review" / "gamma" / "SKILL.md", b"gamma\n")
    _write(src / "config" / "skills" / "smell" / "delta" / "SKILL.md", b"delta\n")
    _write(src / "config" / "blurbs" / "hand-over.md", b"hand over\n")
    _write(src / "config" / "blurbs" / "retrospective.md", b"retro\n")
    _write(src / "config" / "blurbs" / "decoy.md", b"decoy\n")
    _write(src / "config" / "workflows" / "a.json", b"{}\n")
    _write(src / "config" / "workflows" / "b.json", b"[]\n")
    _write(src / "config" / "workflows" / "decoy.txt", b"decoy\n")
    _write(src / "config" / "models" / "static.json", b"static\n")
    _write(src / "config" / "models" / "planner-timing.json", b"timing\n")
    _write(src / "config" / "gateway" / "strata.yaml", b"strata\n")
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
            self.assertEqual(sorted(p.name for p in (lib / "sofa").iterdir()),
                             ["__init__.py", "controller.py"])
            self.assertTrue((lib / "ottoman" / "__init__.py").is_file())
            self.assertTrue((lib / "diwan" / "__init__.py").is_file())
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
            process = config / "process"
            self.assertEqual(sorted(p.name for p in process.iterdir()), sorted(CONFIG_NAMES))
            self.assertEqual((process / "process.mvp.yaml").read_bytes(), b"process.mvp.yaml\n")
            for group, names in (("process", ["alpha", "beta"]), ("review", ["gamma"]), ("smell", ["delta"])):
                skills = config / "skills" / group
                self.assertEqual(sorted(p.name for p in skills.iterdir()), names)
                for name in names:
                    self.assertEqual(
                        (skills / name / "SKILL.md").read_bytes(), (name + "\n").encode())
            self.assertFalse((config / "skills" / "process" / "alpha" / "notes.txt").exists())
            self.assertEqual(sorted(p.name for p in (config / "blurbs").iterdir()),
                             ["hand-over.md", "retrospective.md"])
            self.assertEqual(sorted(p.name for p in (config / "workflows").iterdir()),
                             ["a.json", "b.json"])
            models = config / "models"
            self.assertEqual(sorted(p.name for p in models.iterdir()),
                             ["planner-timing.json", "static.json"])
            self.assertEqual((models / "static.json").read_bytes(), b"static\n")
            self.assertEqual((models / "planner-timing.json").read_bytes(), b"timing\n")
            self.assertEqual((config / "gateway" / "strata.yaml").read_bytes(), b"strata\n")
            launcher = prefix / "bin" / "sofa"
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            data = launcher.read_bytes()
            self.assertTrue(data.startswith(b"#!"))
            self.assertNotIn(b"\r\n", data)

            installer.install(src, prefix)
            self.assertEqual(
                sorted(p.name for p in (config / "process").iterdir()), sorted(CONFIG_NAMES)
            )
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            self.assertTrue(launcher.read_bytes().startswith(b"#!"))

    def test_c8_refuses_to_overwrite_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            sentinel = root / "sentinel.txt"
            sentinel.write_bytes(b"keep\n")
            target = prefix / "share" / "sofa" / "config" / "models" / "static.json"
            target.parent.mkdir(parents=True)
            target.symlink_to(sentinel)
            with self.assertRaises(ValueError) as ctx:
                installer.install(src, prefix)
            self.assertIn("refusing to overwrite symlink", str(ctx.exception))
            self.assertEqual(sentinel.read_bytes(), b"keep\n")


class InstallTests(unittest.TestCase):
    def test_declared_modules_match_the_tree(self):
        packaged = install.package_files(REPO_ROOT)
        expected = {path.relative_to(REPO_ROOT / "src")
                    for package in install.PACKAGES
                    for path in (REPO_ROOT / "src" / package).rglob("*.py")}
        self.assertEqual({destination for _source, destination in packaged}, expected)
        self.assertIsInstance(install.package_files(REPO_ROOT), list)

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

    def test_installed_launcher_from_source_is_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            install.install(REPO_ROOT, prefix)
            data = (prefix / "bin/sofa").read_bytes()
            self.assertEqual((prefix / "bin/sofa").stat().st_mode & 0o777, 0o755)
            self.assertTrue(data.startswith(b"#!"))
            self.assertNotIn(b"\r\n", data)
            self.assertIn(b"sys.path.insert(0,", data)

    def test_documented_install_contract_is_pinned(self):
        readme = (REPO_ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('python3 src/install/install.py --prefix "$HOME/devtools"', readme)
        self.assertEqual(
            (REPO_ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines()[0],
            'PyYAML>=6.0.2,<7')
        self.assertIn('default=Path.home() / "devtools"',
                      (REPO_ROOT / 'src' / 'install' / 'install.py').read_text(encoding='utf-8'))
        launcher = (REPO_ROOT / 'src' / 'install' / 'sofa').read_text(encoding='utf-8')
        self.assertIn('sys.path.insert(0,', launcher)
        self.assertIn('libexec', launcher)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(os.environ, HOME=str(home), PYTHONPATH=str(REPO_ROOT / "src"))
            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / 'src' / 'install' / 'install.py')],
                env=env, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = home / 'devtools' / 'bin' / 'sofa'
            self.assertTrue(installed.exists(), result.stdout + result.stderr)
            self.assertEqual(installed.stat().st_mode & 0o777, 0o755)

    def test_installed_installer_finds_the_launcher_from_the_source_tree(self):
        import importlib.util
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            _write(src / "src" / "install" / "sofa",
                   b"#!/usr/bin/python3 -I\n# launcher\n", 0o755)
            prefix = root / "prefix"
            installed_lib = prefix / "libexec" / "sofa"
            (installed_lib / "sofa").mkdir(parents=True)
            copied = installed_lib / "install.py"
            shutil.copyfile(install.__file__, copied)
            spec = importlib.util.spec_from_file_location("installed_sofa_installer", copied)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.install(src, prefix)
            launcher = (prefix / "bin" / "sofa").read_bytes()
            self.assertIn(b"launcher", launcher)
            self.assertNotIn(b"\r\n", launcher)

    def test_install_py_passes_pinned_ruff(self):
        result = subprocess.run(
            [sys.executable, '-m', 'ruff', 'check', 'src/install/install.py'],
            cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class NoToolLinkTest(unittest.TestCase):
    """C1/C2/C5: install() links no bd/dolt tools and keeps install(source, prefix).

    Added by the protect-tests step of task
    sofa-3b8159eeb2bcda1fa6bf77fed1840257 after link_tools() left install.py:
    a host keeping bd/dolt under ~/.sofa/tools gets no link under prefix/bin,
    the sofa launcher stays executable, and install() keeps its two-argument
    contract. Protected: do not edit, skip or delete.
    """

    def test_no_tool_links_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            home = root / "home"
            for tool in ("bd", "dolt"):
                _write(home / ".sofa" / "tools" / tool / "1.2.3" / tool,
                       b"#!/bin/sh\n", 0o755)
            prefix = root / "prefix"
            with mock.patch.dict(os.environ, {"HOME": str(home)}):
                installer.install(src, prefix)

            for tool in ("bd", "dolt"):
                self.assertFalse((prefix / "bin" / tool).exists())
                self.assertFalse((prefix / "bin" / tool).is_symlink())
            launcher = prefix / "bin" / "sofa"
            self.assertTrue(launcher.exists())
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            self.assertNotIn("home",
                             inspect.signature(installer.install).parameters)

    def test_install_keeps_the_two_argument_contract(self):
        parameters = list(inspect.signature(installer.install).parameters)
        self.assertNotIn("home", parameters)
        self.assertEqual(parameters, ["source", "prefix", "gateway"])


class RevisionMarkerTest(unittest.TestCase):
    """C3-revision-marker: install() records the installed revision.

    Added by the protect-tests step of task sofa-aa9b67add16c0999cd9000bdb157d23e
    (acceptance test written before implementation, high risk):
    install() into a prefix from a git checkout writes
    prefix/libexec/sofa/.revision with `git rev-parse HEAD` of that source,
    and "unknown" when the source is not a git checkout. The marker file path
    is read directly, independent of deploy.py. ExistingArtifactsTest stays
    untouched. Protected: do not edit, skip or delete.
    """

    def test_c3_revision_marker_is_the_git_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            git_env = dict(
                os.environ,
                GIT_AUTHOR_NAME="c3",
                GIT_AUTHOR_EMAIL="c3@example.com",
                GIT_COMMITTER_NAME="c3",
                GIT_COMMITTER_EMAIL="c3@example.com",
            )

            def git(*argv):
                return subprocess.run(
                    ["git", *argv], cwd=src, env=git_env,
                    capture_output=True, text=True, check=True)

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "c3")
            head = git("rev-parse", "HEAD").stdout.strip()
            self.assertTrue(head)

            prefix = root / "prefix"
            installer.install(src, prefix)
            marker = prefix / "libexec" / "sofa" / ".revision"
            self.assertTrue(marker.is_file())
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), head)

            plain_src = _source(root / "plain")
            plain_prefix = root / "plain-prefix"
            installer.install(plain_src, plain_prefix)
            plain_marker = plain_prefix / "libexec" / "sofa" / ".revision"
            self.assertTrue(plain_marker.is_file())
            self.assertEqual(plain_marker.read_text(encoding="utf-8").strip(), "unknown")


class RevisionMarkerGuardTest(unittest.TestCase):
    """Regression cases the review found unpinned around the revision marker.

    Added by the implement step of task sofa-aa9b67add16c0999cd9000bdb157d23e
    to answer review findings: the symlink refusal, the toplevel-mismatch branch
    of _revision and the git-less fallback each need an executable case. The
    protected RevisionMarkerTest and ExistingArtifactsTest stay untouched.
    """

    def test_marker_refuses_to_overwrite_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            sentinel = root / "sentinel.txt"
            sentinel.write_bytes(b"keep\n")
            marker = prefix / "libexec" / "sofa" / ".revision"
            marker.parent.mkdir(parents=True)
            marker.symlink_to(sentinel)
            with self.assertRaises(ValueError) as ctx:
                installer.install(src, prefix)
            self.assertIn("refusing to overwrite symlink", str(ctx.exception))
            self.assertEqual(sentinel.read_bytes(), b"keep\n")
            self.assertTrue(marker.is_symlink())

    def test_subdirectory_of_a_checkout_records_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            src = _source(repo)
            git_env = dict(
                os.environ,
                GIT_AUTHOR_NAME="c3",
                GIT_AUTHOR_EMAIL="c3@example.com",
                GIT_COMMITTER_NAME="c3",
                GIT_COMMITTER_EMAIL="c3@example.com",
            )

            def git(*argv):
                return subprocess.run(
                    ["git", *argv], cwd=repo, env=git_env,
                    capture_output=True, text=True, check=True)

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "c3")
            self.assertTrue(git("rev-parse", "HEAD").stdout.strip())

            prefix = root / "prefix"
            installer.install(src, prefix)
            marker = prefix / "libexec" / "sofa" / ".revision"
            self.assertTrue(marker.is_file())
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), "unknown")

    def test_missing_git_records_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _source(root)
            prefix = root / "prefix"
            with mock.patch.object(install.shutil, "which", return_value=None):
                installer.install(src, prefix)
            marker = prefix / "libexec" / "sofa" / ".revision"
            self.assertTrue(marker.is_file())
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), "unknown")


if __name__ == '__main__':
    unittest.main()
