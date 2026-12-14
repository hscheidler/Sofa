"""Regression and acceptance guards for the `sofa --help` usage metavar.

The metavar literal in sofa.project.main() must name exactly the subcommands an
operator can run, and the parent help listing must keep its documented wording.
These cases carry done criteria C1 (list is listed) and C5 (listing unchanged
plus list) for the usage-metavar task; the implementing step may not edit them.
"""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# The documented listing: the nine pre-existing public subcommands in their
# current order, plus the new `list` command appended at the tail.
EXPECTED_METAVAR = ["init", "import-chufu-todo", "file", "report", "dashboard",
                    "launch", "shutdown", "status", "gateway", "list"]

METAVAR_PATTERN = re.compile(r"\{([a-z][a-z0-9-]*(?:,[a-z][a-z0-9-]*)*)\}")

DOCUMENTED_WORDING = {
    "init": "initialize project configuration and the local issue store",
    "import-chufu-todo": "explicitly import Chufu's working TODO.md",
    "file": "file one trusted internal issue for intake",
    "report": "print a read-only work and ledger status report",
    "dashboard": "print the read-only operator dashboard",
    "gateway": "run the machine-level LiteLLM gateway shared by every Sofa instance",
    "launch": "start the configured project controller",
    "shutdown": "drain and stop the controller",
    "status": "show controller, ready work and health",
}

DASHBOARD_DESCRIPTION = ("print a read-only operator dashboard: queue, step, "
                         "controller and ledger status")


def _run_sofa(*args):
    env = dict(os.environ)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(REPO / "src") + (os.pathsep + existing if existing else "")
    return subprocess.run([sys.executable, "-m", "sofa.project", *args],
                          capture_output=True, text=True, env=env, timeout=60)


def _usage_tokens():
    out = _run_sofa("--help")
    assert out.returncode == 0, out.stderr
    match = METAVAR_PATTERN.search(out.stdout)
    assert match, out.stdout
    return match.group(1).split(",")


def _help_text(*args):
    out = _run_sofa(*args)
    assert out.returncode == 0, out.stderr
    return " ".join(out.stdout.split())


class UsageMetavarListsSubcommands(unittest.TestCase):
    """C1: the usage metavar includes every public subcommand, list included."""

    def test_usage_metavar_includes_list(self):
        self.assertIn("list", _usage_tokens())


class UsageMetavarTruthGuard(unittest.TestCase):
    """C5: the metavar names exactly the documented public commands, in order."""

    def test_metavar_names_exactly_the_listed_subcommands(self):
        self.assertEqual(_usage_tokens(), EXPECTED_METAVAR)

    def test_every_metavar_token_is_a_runnable_subcommand(self):
        for token in _usage_tokens():
            with self.subTest(token=token):
                probe = _run_sofa(token, "--help")
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertIn("usage:", probe.stdout)


class HelpWordingUnchangedGuard(unittest.TestCase):
    """C5: the parent listing keeps each subcommand's documented wording."""

    def test_the_parent_help_listing_keeps_the_documented_wording(self):
        listing = _help_text("--help")
        for token, wording in DOCUMENTED_WORDING.items():
            with self.subTest(command=token):
                self.assertIn(wording, listing)
        self.assertIn(DASHBOARD_DESCRIPTION, _help_text("dashboard", "--help"))


if __name__ == "__main__":
    unittest.main()
