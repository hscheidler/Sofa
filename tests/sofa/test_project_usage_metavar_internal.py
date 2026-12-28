"""In-process sensors for build_parser() and main() help rendering."""

import argparse
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from sofa import project

REPO = Path(__file__).resolve().parents[2]
METAVAR_PATTERN = re.compile(r"\{([a-z][a-z0-9-]*(?:,[a-z][a-z0-9-]*)*)\}")
GATEWAY_WORDING = "run the machine-level LiteLLM gateway shared by every Sofa instance"


def _subparsers(parser):
    return next(
        action for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )


def _public_names(parser):
    return {
        name for name in _subparsers(parser).choices
        if not name.startswith("_")
    }


def _metavar_names(parser):
    metavar = _subparsers(parser).metavar
    if not isinstance(metavar, str):
        raise AssertionError(metavar)
    match = METAVAR_PATTERN.search(metavar)
    if match is None:
        raise AssertionError(metavar)
    return set(match.group(1).split(","))


class ParserBuilderTests(unittest.TestCase):
    """B1/B2: builder and main help carry the derived public metavar."""

    def test_builder_returns_independent_renderable_parsers(self):
        first = project.build_parser()
        second = project.build_parser()
        self.assertIsNot(first, second)
        self.assertIn("usage:", first.format_help())
        self.assertIn("usage:", second.format_help())
        expected = _public_names(first)
        first_names = _metavar_names(first)
        second_names = _metavar_names(second)
        self.assertEqual(first_names, expected)
        self.assertEqual(second_names, expected)
        self.assertIn("list", first_names)
        self.assertIn("reconcile-prs", first_names)
        self.assertIn("quality", first_names)
        self.assertNotIn("_controller", first_names)
        self.assertNotIn("_plan", first_names)

    def test_main_help_matches_builder(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "200"}):
            expected = project.build_parser().format_help()
            out = io.StringIO()
            with mock.patch("sys.argv", ["sofa", "--help"]):
                with mock.patch("sys.stdout", out):
                    with self.assertRaises(SystemExit) as stopped:
                        project.main()
            self.assertEqual(stopped.exception.code, 0)
            rendered = out.getvalue()
            self.assertEqual(rendered, expected)
            self.assertIn("Manage a project's issue store and workflow.", rendered)
            self.assertIn(GATEWAY_WORDING, rendered)
            rendered_match = METAVAR_PATTERN.search(rendered)
            self.assertIsNotNone(rendered_match, rendered)
            rendered_names = set(rendered_match.group(1).split(","))
            self.assertIn("list", rendered_names)
            self.assertIn("reconcile-prs", rendered_names)
            self.assertIn("quality", rendered_names)
            parser = project.build_parser()
            self.assertEqual(_metavar_names(parser), _public_names(parser))
            env = dict(os.environ)
            env["COLUMNS"] = "200"
            env["PYTHONPATH"] = str(REPO / "src")
            probe = subprocess.run(
                [sys.executable, "-m", "sofa.project", "--help"],
                capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertEqual(probe.stdout, expected)


if __name__ == "__main__":
    unittest.main()
