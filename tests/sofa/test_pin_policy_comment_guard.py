"""Guard for the pin-policy comment in pyproject.toml (criterion c9-build-and-suite).

Task sofa-b1da9cbeccfdfb86dc3263e80bc5ecf9 ("Build and full suite green")
documents the defect-handling policy of the pinned lint and type gate in the
[tool.ruff] comment block: a diagnostic the pinned rule set reports is a
defect to fix in code, never something to silence by widening ``select``,
adding an ``ignore``, or narrowing the mypy ``files`` list.

This case carries the criterion for the protection base
5aa34ba7d3e303bcf9ef862ad0b1dd8abc1fb59b: it passes at the protection head
and fails when the implementation is reverted to the base, because the policy
lines do not exist there. The wrong change it catches is an implementer
deleting or rewording the policy lines so the never-silence rule is no longer
documented above the pin it governs.
"""

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = REPO_ROOT / "pyproject.toml"

POLICY_LINES = (
    "# A diagnostic this pin reports is a defect: fix the code, never widen",
    "# `select`, add an ignore, or narrow the mypy `files` list to silence it.",
)


class PinPolicyCommentGuard(unittest.TestCase):
    def test_the_pin_policy_lines_stay_above_the_pinned_select(self):
        text = PYPROJECT.read_text(encoding="utf-8")
        lines = text.splitlines()
        for line in POLICY_LINES:
            self.assertIn(
                line,
                lines,
                "the pin-policy comment in [tool.ruff] is part of the documented "
                "gate contract: a reported diagnostic is a defect to fix in "
                "code, never to silence by widening select, adding an ignore "
                "or narrowing the mypy files list",
            )
        # The policy must sit inside the [tool.ruff] comment block, above the
        # select pin it governs.
        policy_index = lines.index(POLICY_LINES[0])
        select_index = None
        for index, line in enumerate(lines):
            if line.startswith("select = ["):
                select_index = index
                break
        self.assertIsNotNone(
            select_index,
            "pyproject.toml must keep the pinned select line",
        )
        self.assertLess(
            policy_index,
            select_index,
            "the pin-policy lines must stay above the select pin they govern",
        )


if __name__ == "__main__":
    unittest.main()
