"""Guard for config/process/process.sofa.yaml project_checks.sofa (criterion c6-build-suite).

Pins the documented check commands: lint, types and the full unfiltered unit
discovery. Dropping a command or filtering the suite fails this guard.
"""

import unittest
from pathlib import Path

PROCESS_YAML = Path(__file__).resolve().parents[2] / "config" / "process" / "process.sofa.yaml"

LINT = '- { name: lint, cmd: "python -m ruff check .", expect: exit-zero }'
TYPES = '- { name: types, cmd: "python -m mypy src/sofa src/ottoman src/diwan", expect: exit-zero }'
UNIT = (
    '- { name: unit-tests, cmd: "PYTHONPATH=src python -m unittest discover -s tests '
    "-t . -p 'test_*.py'\", expect: full-unfiltered-suite-passed }"
)


class ProcessCheckCommandsGuard(unittest.TestCase):
    def test_sofa_checks_pin_lint_types_and_full_unfiltered_suite(self):
        text = PROCESS_YAML.read_text(encoding="utf-8")
        self.assertIn(LINT, text)
        self.assertIn(TYPES, text)
        self.assertIn(UNIT, text)
