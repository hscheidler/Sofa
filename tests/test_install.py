import shutil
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


if __name__ == '__main__':
    unittest.main()
