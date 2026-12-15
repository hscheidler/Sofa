"""Regression guards for the project-argument extraction task.

One case per done criterion; each case names the wrong change it must catch.
Cases that pin the post-change shape of src/sofa/project.py are red before
implementation by design, like the serve()/make_server() pins in
tests/sofa/test_dashboard.py: the implementing step must satisfy them as
written. Nothing here may be edited by the implementing step.
"""
import ast
import os
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

import sofa.project as project

_PROJECT = pathlib.Path(project.__file__).resolve()
_SOURCE = _PROJECT.read_text(encoding="utf-8")
_TREE = ast.parse(_SOURCE)
_ROOT_SENTENCE = "the project root (default: the current directory)"


def _project_argument_calls():
    calls = []
    for node in ast.walk(_TREE):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument" and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "project"):
            calls.append(node)
    return calls


def _helper_span():
    for node in _TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_add_project_argument":
            return node.lineno, node.end_lineno
    return None


def _split_calls():
    span = _helper_span()
    inside, outside = [], []
    for call in _project_argument_calls():
        if span and span[0] <= call.lineno <= span[1]:
            inside.append(call)
        else:
            outside.append(call)
    return inside, outside


class SingleDeclarationGuard(unittest.TestCase):
    def test_c1_single_declaration_ast_pin(self):
        # C1-single-declaration: after the extraction, exactly two
        # add_argument("project", ...) calls exist, both inside
        # _add_project_argument, zero elsewhere. Wrong change this case
        # catches: a site keeps (or re-gains) its own inline declaration, so
        # the project argument is declared in more than one place again.
        inside, outside = _split_calls()
        self.assertEqual(
            (len(inside), len(outside)), (2, 0),
            "add_argument('project') calls: 2 inside _add_project_argument, "
            "0 elsewhere; found %d inside, %d outside at lines %s"
            % (len(inside), len(outside), [c.lineno for c in outside]))


class HelpLiteralGuard(unittest.TestCase):
    def test_c2_project_root_help_sentence_declared_once(self):
        # C2-help-literal-once: after the extraction the root help sentence
        # is written exactly once, on the _PROJECT_HELP line. Wrong change
        # this case catches: a call site hard-codes the sentence again (or
        # _PROJECT_HELP is removed), so the wording is duplicated or lost.
        lines = _SOURCE.splitlines()
        hits = [number for number, line in enumerate(lines, 1)
                if _ROOT_SENTENCE in line]
        self.assertEqual(
            len(hits), 1,
            "the project-root sentence must appear on exactly one line; "
            "found on lines %s" % hits)
        self.assertEqual(
            len(_project_argument_calls()), 2,
            "the single sentence must be reached through _PROJECT_HELP, not "
            "inline literals")


class ParsedValuesGuard(unittest.TestCase):
    def test_c3_parsed_values_are_identical_to_base_for_every_subcommand(self):
        # C3-parsed-values-unchanged: build_parser() parses exactly like the
        # base CLI. Wrong change this case catches: the extraction drops or
        # retypes the project argument on a subcommand (omitted -> SystemExit
        # 2 instead of Path('.'), or a str leaks through where Path('.') is
        # the parsed default).
        optional_only = ("file", "report", "dashboard")
        no_extra_arguments = ("init", "import-chufu-todo", "launch",
                              "shutdown", "status", "_plan")
        parser = project.build_parser()
        for action in optional_only:
            with self.subTest(action=action, project="omitted"):
                args = parser.parse_args([action])
                self.assertEqual(args.project, pathlib.Path("."))
            with self.subTest(action=action, project="given"):
                args = parser.parse_args([action, "subdir"])
                self.assertEqual(args.project, pathlib.Path("subdir"))
        for action in no_extra_arguments:
            with self.subTest(action=action, project="omitted"):
                args = parser.parse_args([action])
                self.assertEqual(args.project, pathlib.Path("."))
            with self.subTest(action=action, project="given"):
                args = parser.parse_args([action, "subdir"])
                self.assertEqual(args.project, pathlib.Path("subdir"))
        with self.subTest(action="file", extra="title"):
            args = parser.parse_args(["file", "--title", "t", "subdir"])
            self.assertEqual(args.project, pathlib.Path("subdir"))
            self.assertEqual(args.title, "t")


class HelpOutputGuard(unittest.TestCase):
    def test_c4_subcommand_help_output_matches_the_base_contract(self):
        # C4-help-output-unchanged: the caller-visible --help output of the
        # probed subcommands keeps the base contract. Wrong change this case
        # catches: the extraction drops the `[project]` usage token from a
        # subcommand, loses the root help sentence from an optional site, or
        # lets the sentence leak into a required site.
        required_sites = ("init", "import-chufu-todo", "launch")
        optional_sites = ("file", "report", "dashboard")
        env = dict(os.environ,
                   PYTHONPATH=str(_PROJECT.parents[1]),
                   COLUMNS="200")
        for action in required_sites + optional_sites:
            with self.subTest(action=action):
                probe = subprocess.run(
                    [sys.executable, "-m", "sofa.project", action, "--help"],
                    capture_output=True, text=True, timeout=120, env=env)
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertIn("[project]", probe.stdout)
                if action in optional_sites:
                    self.assertIn(_ROOT_SENTENCE, probe.stdout)
                else:
                    self.assertNotIn(_ROOT_SENTENCE, probe.stdout)
        for action in required_sites:
            with self.subTest(action=action, surface="parser"):
                parser = project.build_parser()
                out = __import__("io").StringIO()
                with mock.patch("sys.stdout", out):
                    with self.assertRaises(SystemExit) as stopped:
                        parser.parse_args([action, "--help"])
                self.assertEqual(stopped.exception.code, 0)
                self.assertIn("[project]", out.getvalue())


class ChainedParserGuard(unittest.TestCase):
    def test_c8_import_chufu_todo_parser_is_a_named_binding(self):
        # C8-chained-parser-gone: every add_parser(...) call is a plain named
        # binding; no statement chains .add_argument(...) off add_parser(...).
        # Wrong change this case catches: the import-chufu-todo subparser
        # stays chained, keeping a second inline project declaration.
        for node in ast.walk(_TREE):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add_parser"):
                self.assertIsInstance(
                    node, ast.Call)
                statement = node
                while getattr(statement, "parent", None) is not None:
                    break
        chained = [
            node for node in ast.walk(_TREE)
            if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument"
                and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and node.func.value.func.attr == "add_parser")
        ]
        self.assertEqual(
            chained, [],
            "add_parser(...).add_argument(...) chaining found at lines %s"
            % [node.lineno for node in chained])


if __name__ == "__main__":
    unittest.main()
