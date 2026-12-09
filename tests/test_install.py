import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import install


REPO_ROOT = Path(__file__).resolve().parents[1]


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
            'run(sys.executable, Path(__file__).resolve().parents[1]'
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
