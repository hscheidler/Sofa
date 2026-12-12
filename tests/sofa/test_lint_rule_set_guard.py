"""Guard for the pinned lint rule set (task sofa-28408981b49963af52d01341c4446cb2, criterion C2).

`python -m ruff check .` judges what `pyproject.toml` pins. This case is the
regression guard recorded before implementation and restores the sensor the
verified tree was missing; it fails when the pin is narrowed (the mutation it
was written against is `select = ["E4", "E9", "F"]` -> `["E4", "E9"]`),
when an ignore/exclude override is added to `[tool.ruff]`/`[tool.ruff.lint]`,
or when a shadow ruff config file appears next to `pyproject.toml`.
"""

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = REPO_ROOT / "pyproject.toml"

PINNED_SELECT = ["E4", "E9", "F"]

# Keys that would narrow the pinned rule set or the set of files it is applied to.
NARROWING_KEYS = (
    "ignore",
    "extend-ignore",
    "per-file-ignores",
    "extend-per-file-ignores",
    "exclude",
    "extend-exclude",
)

# A ruff config beside pyproject.toml would shadow the pinned rule set.
SHADOW_CONFIG_NAMES = ("ruff.toml", ".ruff.toml")


def _select_rules(text):
    """Return the codes of the `select = [...]` line inside [tool.ruff.lint]."""
    in_lint = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_lint = stripped == "[tool.ruff.lint]"
            continue
        if in_lint and stripped.startswith("select"):
            _, _, value = stripped.partition("=")
            value = value.strip()
            if not (value.startswith("[") and value.endswith("]")):
                return []
            return [item.strip().strip('"').strip("'") for item in value[1:-1].split(",") if item.strip()]
    return []


def _narrowing_lines(text):
    """Return the lines that would narrow the pinned rule set or the checked file set."""
    found = []
    for line in text.splitlines():
        stripped = line.strip()
        for key in NARROWING_KEYS:
            headers = ("[tool.ruff." + key + "]", "[tool.ruff.lint." + key + "]")
            if stripped.startswith(key + " =") or stripped.startswith(key + "=") or stripped in headers:
                found.append(stripped)
    return found


class TestPinnedLintRuleSet(unittest.TestCase):
    """Mutation the case was written against: `select` loses "F" (becomes ["E4", "E9"])."""

    def test_pinned_ruff_rule_set_flags_f401_f821_and_syntax_errors(self):
        text = PYPROJECT.read_text(encoding="utf-8")
        select = _select_rules(text)
        self.assertEqual(select, PINNED_SELECT, "pyproject.toml must pin the lint rule set")
        # "F" flags unused imports (F401) and undefined names (F821); "E9" flags syntax errors.
        self.assertIn("F", select)
        self.assertIn("E9", select)
        self.assertEqual(_narrowing_lines(text), [], "an ignore/exclude override narrows the pinned check")
        for name in SHADOW_CONFIG_NAMES:
            self.assertFalse((REPO_ROOT / name).exists(), f"{name} would shadow pyproject.toml")

    def test_the_repository_passes_the_pinned_ruff_check(self):
        # The profile baseline runs `ruff check .` over the whole tree, so one unused import anywhere turns every
        # task red before it starts. Run the same command here so a stray import fails the unit suite instead of
        # only the sandbox check. The rule set is pinned by the test above.
        result = subprocess.run([sys.executable, "-m", "ruff", "check", "."],
                                cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
