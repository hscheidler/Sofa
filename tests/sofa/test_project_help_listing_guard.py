"""Guard: the parent help listing stays inside the usage metavar.

Task sofa-17ca73c8b2e0dfe82724d764476730d7. Three sensors:

- C1: every public registration in sofa.project.build_parser() is named once
  by the rendered usage metavar, and every subcommand the parent help listing
  shows is named by that metavar.
- C2: the internal parsers ``_controller`` and ``_plan`` stay out of the
  registrations, the metavar braces and the listing; gaining ``help=`` fails.
- C3: the real entry point ``python -m sofa.project --help`` exits 0 and
  carries every public registration in the usage metavar and the expected
  help-listed names in the listing.

Superseded sensor (C0): tests/sofa/test_project_usage_metavar_internal.py
is absent from the tree and is recorded superseded, never reused as the
red: it called ``main(dotted-name)`` although ``main()`` takes no argv
(src/sofa/project.py:176), so its failure was a harness bug, not a product
defect. The sys.argv patch form from tests/sofa/test_dashboard.py:822-831
replaces it. No implementation task depends on the superseded file.
"""
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from sofa import project

_SOURCE = Path(__file__).resolve().parents[2] / "src" / "sofa" / "project.py"
INTERNAL = ("_controller", "_plan")


def _subparsers_action():
    """The parent parser's subparser action, read from the real builder."""
    import argparse
    return next(
        action for action in project.build_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    )


def _registered_public_names():
    """Public subcommands registered on the built parser."""
    return {
        name for name in _subparsers_action().choices
        if not name.startswith("_")
    }


def _registered_listing_names():
    """Public registrations that carry help= and so reach the parent listing."""
    return {
        choice.dest for choice in _subparsers_action()._choices_actions
        if not choice.dest.startswith("_")
    }


def _parent_help_text():
    """Run project.main() under `sofa --help` and return the printed help."""
    out = io.StringIO()
    with mock.patch.dict(os.environ, {"COLUMNS": "200"}):
        with mock.patch("sys.argv", ["sofa", "--help"]):
            with mock.patch("sys.stdout", out):
                try:
                    project.main()
                except SystemExit as stop:
                    if stop.code not in (0, None):
                        raise AssertionError(
                            f"sofa --help exited {stop.code}") from None
    return out.getvalue()


def _metavar_tokens(text):
    """Return the subparsers metavar tokens found in the printed help."""
    match = re.search(r"\{([a-z0-9-]+(?:,[a-z0-9-]+)+)\}", text)
    if match is None or "init" not in match.group(1):
        raise AssertionError(
            "the usage metavar naming the subcommands is missing from the "
            "parent help output")
    return match.group(1).split(",")


def _listed_names(text):
    """Return the subcommand names listed under `positional arguments:`."""
    section = text.split("positional arguments:\n", 1)
    if len(section) != 2:
        raise AssertionError("the help output has no positional section")
    names = set()
    for line in section[1].split("\n\n", 1)[0].splitlines():
        entry = re.match(r"^( {2,4})([A-Za-z][A-Za-z0-9_-]*)\s{2}", line)
        if entry:
            names.add(entry.group(2))
    return names


class HelpListingGuardTests(unittest.TestCase):
    """Regression sensors for the parent help contract; protected set."""

    def test_every_listed_subcommand_is_named_by_usage_metavar(self):
        # C1: parse usage braces and the positional listing; the listed set
        # must stay a subset of the metavar tokens. Wrong change: a public
        # subparser registered without a metavar token.
        text = _parent_help_text()
        tokens = _metavar_tokens(text)
        listed = _listed_names(text)
        registered = _registered_public_names()
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertEqual(set(tokens), registered)
        self.assertEqual(listed, _registered_listing_names())
        self.assertGreaterEqual(len(listed), 1)
        self.assertLessEqual(
            listed, set(tokens),
            f"listing names subcommands the metavar does not: "
            f"{sorted(listed - set(tokens))}")

    def test_internal_commands_stay_out_of_help(self):
        # C2: `_controller` and `_plan` appear in neither the metavar braces
        # nor the positional listing, and the registration loop keeps their
        # None summaries: gaining help= fails here. Wrong change: an internal
        # parser given a help string.
        text = _parent_help_text()
        tokens = _metavar_tokens(text)
        listed = _listed_names(text)
        registered = _registered_public_names()
        expected_listing = _registered_listing_names()
        for name in INTERNAL:
            self.assertNotIn(name, tokens)
            self.assertNotIn(name, listed)
            self.assertNotIn(name, text)
            self.assertNotIn(name, registered)
            self.assertNotIn(name, expected_listing)
        source = _SOURCE.read_text(encoding="utf-8")
        self.assertIn('("_controller", None), ("_plan", None)):', source,
                      "internal parsers must stay registered without help=")

    def test_the_public_names_reach_the_real_cli_help(self):
        # C3: the documented verify-done command `python -m sofa.project
        # --help` exits 0 and carries every public registration in the usage
        # metavar and every help-listed registration in the listing. Wrong
        # change: a public name dropping out of the metavar while its parser
        # stays.
        probe = subprocess.run(
            [sys.executable, "-m", "sofa.project", "--help"],
            capture_output=True, text=True, timeout=120,
            env=dict(os.environ, COLUMNS="200",
                     PYTHONPATH=str(_SOURCE.parents[1])))
        self.assertEqual(probe.returncode, 0, probe.stderr)
        text = probe.stdout
        tokens = _metavar_tokens(text)
        listed = _listed_names(text)
        registered = _registered_public_names()
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertEqual(set(tokens), registered)
        self.assertEqual(listed, _registered_listing_names())
        for name in registered:
            self.assertIn(name, tokens, f"{name} missing from the usage metavar")
        for name in _registered_listing_names():
            self.assertIn(name, listed, f"{name} missing from the help listing")


if __name__ == "__main__":
    unittest.main()
