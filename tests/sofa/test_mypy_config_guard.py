'''Regression guards for the declared mypy configuration (criterion C3).

Task sofa-dae8585f6f400eb8b5884520c83cc56e makes `python -m mypy src/sofa
src/ottoman src/diwan` (the profile's declared types command) exit 0 with zero
diagnostics while editing only the [tool.mypy] tables in pyproject.toml. The done criterion forbids
reaching exit 0 through suppression and forbids editing sofa/ sources. Each
test below fails for one named wrong change; every one was proven against its
mutation before this file was kept, and all of them belong to the protected
set the implementing agent may not edit.
'''

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'pyproject.toml'
FORBIDDEN_KEYS = ('ignore_errors', 'disable_error_code')
# Read-only touchpoints named by the task. The guard is the exact bare import line, not its
# line number: unrelated import additions legitimately shift lines in these modules.
YAML_IMPORT_FILES = (
    'src/sofa/chufu.py',
    'src/sofa/preflight.py',
    'src/sofa/profile.py',
)


def toml_tables(text):
    '''Split a TOML document into (header, body) chunks at header lines.'''
    tables = []
    header = None
    body = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('[') and stripped.endswith(']'):
            if header is not None:
                tables.append((header, '\n'.join(body)))
            header = stripped
            body = []
        elif header is not None:
            body.append(line)
    if header is not None:
        tables.append((header, '\n'.join(body)))
    return tables


def code(body):
    '''Body text without comment lines, so prose cannot satisfy a pin.'''
    return '\n'.join(
        line for line in body.splitlines() if not line.strip().startswith('#'))


class MypyConfigGuard(unittest.TestCase):

    def setUp(self):
        self.tables = toml_tables(CONFIG.read_text(encoding='utf-8'))

    def mypy_bodies(self):
        return [(header, body) for header, body in self.tables
                if header == '[tool.mypy]'
                or header.startswith('[[tool.mypy.overrides]]')]

    def test_main_table_pins_the_sofa_scan(self):
        # Criterion C3, promise: the profile's declared types command is
        # unchanged, so `python -m mypy src/sofa src/ottoman src/diwan` keeps
        # its [tool.mypy] table and files still names the sofa package.
        # Wrong change caught: deleting the [tool.mypy] table or repointing
        # `files` away from sofa, silently changing what the declared command
        # examines.
        mains = [body for header, body in self.tables if header == '[tool.mypy]']
        self.assertEqual(len(mains), 1, 'expected exactly one [tool.mypy] table')
        self.assertIn('files = ["src/sofa", "src/ottoman", "src/diwan"]', code(mains[0]),
                      'the [tool.mypy] files list must keep scanning the packages')

    def test_no_suppression_keys_in_mypy_tables(self):
        # Criterion C3: exit 0 must come from a correct configuration, not
        # from silenced diagnostics.
        # Wrong change caught: `ignore_errors = true` or `disable_error_code`
        # added to [tool.mypy] or to any [[tool.mypy.overrides]] entry, such
        # as a module override that mutes every diagnostic for the package.
        for header, body in self.mypy_bodies():
            text = code(body)
            for key in FORBIDDEN_KEYS:
                match = re.search(rf'^\s*{key}\s*=', text, re.MULTILINE)
                self.assertIsNone(
                    match,
                    f'{key} under {header} is forbidden: C3 requires zero '
                    'diagnostics without suppression')

    def test_yaml_missing_imports_stay_scoped_to_the_override(self):
        # Design promise: yaml is covered by a scoped override (T1), not by
        # weakened defaults.
        # Wrong change caught: replacing the yaml override with a top-level
        # ignore_missing_imports or a package-wide module override, which
        # suppresses missing-import diagnostics for the whole tree.
        mains = [body for header, body in self.tables if header == '[tool.mypy]']
        if mains:
            self.assertNotIn('ignore_missing_imports', code(mains[0]),
                             'missing-import suppression must stay scoped to '
                             'the yaml override')
        overrides = [body for header, body in self.tables
                     if header == '[[tool.mypy.overrides]]']
        self.assertTrue(overrides, 'the yaml override table was removed; yaml '
                                   'stubs are not installed in this project')
        for body in overrides:
            text = code(body)
            self.assertTrue(
                re.search(r'^\s*ignore_missing_imports\s*=\s*true\b', text, re.MULTILINE),
                'every mypy override must carry ignore_missing_imports = true')
            entries = re.findall(r'^\s*module\s*=\s*(\S+)', text, re.MULTILINE)
            self.assertTrue(entries, 'an override without a module list would '
                                     'apply to every module')
            for entry in entries:
                self.assertIn('yaml', entry,
                              f'override module {entry} is outside the '
                              'promised yaml scope')

    def test_sofa_yaml_import_lines_are_untouched(self):
        # Design promise: sofa/ sources are read-only for this change.
        # Wrong change caught: annotating or rewriting a sofa/ source to dodge
        # the missing-stubs diagnostic in-source, e.g. removing `import yaml`
        # or appending a type-ignore comment to it.
        for relative in YAML_IMPORT_FILES:
            source = (ROOT / relative).read_text(encoding='utf-8')
            self.assertEqual(
                source.splitlines().count('import yaml'), 1,
                f'{relative} must keep one bare `import yaml` line; the fix must '
                'stay inside the pyproject.toml mypy tables')

    def test_the_repository_passes_the_pinned_mypy_check(self):
        # The profile baseline runs mypy over the three source packages, so a stale path or a new type error
        # anywhere turns every task red before it starts. Run the same command here so it fails the unit suite.
        # A shared .mypy_cache answers exit 0 from earlier runs without rechecking a mutated source, so the
        # guard runs against a fresh cache and its assertion is reached on every execution.
        with tempfile.TemporaryDirectory() as cache:
            result = subprocess.run(
                [sys.executable, '-m', 'mypy', 'src/sofa', 'src/ottoman', 'src/diwan'],
                cwd=ROOT, capture_output=True, text=True, check=False,
                env={**os.environ, 'MYPY_CACHE_DIR': cache})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
