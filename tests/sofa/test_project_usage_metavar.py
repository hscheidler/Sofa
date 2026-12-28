"""Regression and acceptance guards for the `sofa --help` usage metavar.

The metavar derived in sofa.project.build_parser() must name exactly the public
registered subcommands, and the parent help listing must keep its documented
wording. These cases carry the usage-metavar done criteria; the implementing
step may not edit them.
"""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

def _subparsers_action(parser):
    import argparse
    return next(
        action for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )


def _public_registrations(parser):
    """Public top-level choices, in registration order."""
    return [
        name for name in _subparsers_action(parser).choices
        if not name.startswith("_")
    ]


def _metavar_tokens(parser):
    metavar = _subparsers_action(parser).metavar
    assert isinstance(metavar, str), metavar
    match = METAVAR_PATTERN.search(metavar)
    assert match, metavar
    return match.group(1).split(",")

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
    env["COLUMNS"] = "200"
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
    """C1: the metavar names every public registration once, with no extras."""

    def test_metavar_names_exactly_the_listed_subcommands(self):
        from sofa import project
        parser = project.build_parser()
        tokens = _usage_tokens()
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertEqual(set(tokens), set(_public_registrations(parser)))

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


class UsageMetavarTests(unittest.TestCase):
    """C1/C2: the metavar follows public registrations, not a literal."""

    def test_metavar_matches_public_registrations(self):
        from sofa import project
        parser = project.build_parser()
        tokens = _metavar_tokens(parser)
        self.assertEqual(set(tokens), set(_public_registrations(parser)))
        self.assertIn("list", tokens)
        self.assertIn("reconcile-prs", tokens)
        self.assertIn("quality", tokens)
        self.assertNotIn("_controller", tokens)
        self.assertNotIn("_plan", tokens)

    def test_fault_injection_updates_metavar(self):
        import argparse
        from unittest import mock
        from sofa import project

        real_add_subparsers = argparse.ArgumentParser.add_subparsers

        def add_probe(parser, *args, **kwargs):
            actions = real_add_subparsers(parser, *args, **kwargs)
            if kwargs.get("dest") == "action":
                actions.add_parser("probe-dummy")
            return actions

        with mock.patch.object(
            argparse.ArgumentParser, "add_subparsers", add_probe
        ):
            parser = project.build_parser()
        self.assertIn("probe-dummy", _public_registrations(parser))
        self.assertIn("probe-dummy", _metavar_tokens(parser))
        self.assertIn("list", _metavar_tokens(parser))
        self.assertIn("reconcile-prs", _metavar_tokens(parser))
        self.assertIn("quality", _metavar_tokens(parser))


if __name__ == "__main__":
    unittest.main()
