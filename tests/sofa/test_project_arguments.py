"""Parser-behaviour pins for ``sofa.project.build_parser`` (criteria C3 and C4).

One case per criterion; each case names the wrong change it must catch. The
help probes run ``python -m sofa.project <action> --help`` in a subprocess, the
pattern tests/sofa/test_dashboard.py already uses for the dashboard help
contract, so a help regression is visible without a Git checkout behind it.

This module adds coverage only. The post-change shape of src/sofa/project.py is
already pinned by tests/sofa/test_project_argument_guards.py, which stays
untouched.
"""

import io
import os
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

import sofa.project as project

_PROJECT = pathlib.Path(project.__file__).resolve()
_SRC = _PROJECT.parents[1]
_ROOT_SENTENCE = "the project root (default: the current directory)"

# Sites whose --help prints the root sentence: _add_project_argument(documented=True).
DOCUMENTED_SITES = ("file", "report", "dashboard", "list")
# Sites that keep the sentence out of --help: documented defaults to False.
TERSE_SITES = ("init", "import-chufu-todo", "launch", "shutdown", "status", "_plan")
ALL_SITES = DOCUMENTED_SITES + TERSE_SITES

_PROBES = {}


def _probe(action):
    """Run one subprocess help probe; cached so each action is probed once."""
    if action not in _PROBES:
        env = dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200")
        _PROBES[action] = subprocess.run(
            [sys.executable, "-m", "sofa.project", action, "--help"],
            capture_output=True, text=True, timeout=120, env=env)
    return _PROBES[action]


class ParsedValueTests(unittest.TestCase):
    """C3-parsed-values-unchanged: build_parser() parses the base values."""

    def test_c3_omitted_root_parses_to_the_current_directory(self):
        # Wrong change caught: a site's project argument gains required=True or
        # loses its Path('.') default, so `sofa <action>` exits 2 instead of
        # parsing the current directory.
        parser = project.build_parser()
        for action in ALL_SITES:
            with self.subTest(action=action):
                args = parser.parse_args([action])
                self.assertEqual(args.project, pathlib.Path("."))
                self.assertIsInstance(args.project, pathlib.Path)

    def test_c3_a_given_root_parses_to_that_path(self):
        # Wrong change caught: a site drops or retypes the argument, so a given
        # root arrives as a str (or not at all) instead of a Path.
        parser = project.build_parser()
        for action in ALL_SITES:
            with self.subTest(action=action):
                args = parser.parse_args([action, "subdir"])
                self.assertEqual(args.project, pathlib.Path("subdir"))
                self.assertIsInstance(args.project, pathlib.Path)

    def test_c3_site_options_parse_beside_the_root(self):
        # Wrong change caught: an option and the optional positional start
        # consuming each other at one site after the declaration is refactored.
        parser = project.build_parser()
        filed = parser.parse_args(["file", "--title", "t", "subdir"])
        self.assertEqual((filed.title, filed.project), ("t", pathlib.Path("subdir")))
        reported = parser.parse_args(["report", "--json", "subdir"])
        self.assertEqual((reported.json, reported.project), (True, pathlib.Path("subdir")))
        listed = parser.parse_args(["list", "subdir"])
        self.assertEqual(listed.project, pathlib.Path("subdir"))

    def test_c3_controller_still_requires_its_descriptors(self):
        # Wrong change caught: _controller's two required positionals are folded
        # into the optional shape while the project argument is unified, so a
        # private subcommand starts accepting a call it should refuse (exit 2).
        parser = project.build_parser()
        # argparse writes the refusal to stderr; capture it so the expected exit 2
        # adds no "sofa _controller: error: ..." line to the suite log, which the
        # check-build reader reports as a failing unit-tests diagnostic.
        with mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                parser.parse_args(["_controller"])
        self.assertEqual(stopped.exception.code, 2)
        # The project root is declared before the two descriptor positionals,
        # so a given root is the first value on the _controller command line.
        args = parser.parse_args(["_controller", "subdir", "3", "4"])
        self.assertEqual((args.notify_fd, args.listener_fd), (3, 4))
        self.assertEqual(args.project, pathlib.Path("subdir"))

    def test_c3_gateway_takes_no_project_root(self):
        # Wrong change caught: the extraction is applied blanket-wide and hands
        # the machine-level gateway a project root it must not read.
        args = project.build_parser().parse_args(["gateway", "status"])
        self.assertFalse(hasattr(args, "project"))

    def test_c3_main_hands_the_parsed_root_to_project_root(self):
        # Wrong change caught: main() stops reading args.project (or reads a
        # different attribute) after build_parser is extracted from it.
        cases = (("report", ["sofa", "report", "--json", "subdir"], pathlib.Path("subdir")),
                 ("init", ["sofa", "init", "subdir"], pathlib.Path("subdir")),
                 ("status", ["sofa", "status"], pathlib.Path(".")))
        # main() tightens the process umask; restore it so later cases in this
        # process are not affected by the parse probe.
        previous = os.umask(0o022)
        seen = []
        try:
            for name, argv, expected in cases:
                with self.subTest(action=name):
                    with mock.patch("sofa.project.project_root",
                                    side_effect=ValueError("stop")) as root:
                        with mock.patch("sys.argv", argv):
                            with mock.patch("sys.stderr", io.StringIO()):
                                self.assertEqual(project.main(), 1)
                    seen.append(root.call_args.args[0])
        finally:
            os.umask(previous)
        self.assertEqual(seen, [case[2] for case in cases])


class HelpOutputTests(unittest.TestCase):
    """C4-help-output-unchanged: --help keeps the base caller-visible contract."""

    def test_c4_subcommand_help_lists_the_project_argument(self):
        # Wrong change caught: the unified declaration drops the positional from
        # a site, so `sofa <action> --help` no longer offers [project].
        for action in ALL_SITES:
            with self.subTest(action=action):
                probe = _probe(action)
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertIn("[project]", probe.stdout)

    def test_c4_root_help_sentence_follows_the_site_class(self):
        # Wrong change caught: documented=True leaks onto a terse site (or is
        # dropped from an optional one), so the root sentence appears where the
        # base help did not print it, or vanishes where it did.
        for action in DOCUMENTED_SITES:
            with self.subTest(action=action, sentence="printed"):
                probe = _probe(action)
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertIn(_ROOT_SENTENCE, probe.stdout)
        for action in TERSE_SITES:
            with self.subTest(action=action, sentence="absent"):
                probe = _probe(action)
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertNotIn(_ROOT_SENTENCE, probe.stdout)

    def test_c4_parser_help_exits_zero_with_the_project_token(self):
        # Wrong change caught: the subparser stops being reachable through
        # build_parser itself, so only the module entry point looks green.
        parser = project.build_parser()
        for action in ALL_SITES:
            with self.subTest(action=action):
                out = io.StringIO()
                with mock.patch("sys.stdout", out):
                    with self.assertRaises(SystemExit) as stopped:
                        parser.parse_args([action, "--help"])
                self.assertEqual(stopped.exception.code, 0)
                self.assertIn("[project]", out.getvalue())


if __name__ == "__main__":
    unittest.main()
