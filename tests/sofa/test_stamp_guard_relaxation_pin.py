"""Regression guards for the stamp-guard argument-chain relaxation (C5).

The implement step relaxes BindingsStampGuard's digest argument-chain
assertion so the stamp digest may be read directly
(digest(encode([template, op, versions]))), with a trailing .encode(), or
through any single-argument call chain that ends in that List, instead of
only the strict digest(stamp_bytes(encode([...]))) shape. These guards
execute the real matcher on synthetic bindings() returns, so the
relaxation keeps its discriminating power: it must still reject list drift
and a reordered digest position, and it must accept the inlined shapes
rather than false-failing on them.
"""

import inspect
import unittest
from pathlib import Path

import tests.sofa.test_bindings_stamp_guard as stamp_guard
from sofa import project_planner

GUARD_FILE = Path(__file__).resolve().parent / "test_bindings_stamp_guard.py"

BINDINGS_PARAMS = "template, op, versions, p, files, declared, project"


def _bindings_return(argument):
    return ("def bindings(%s):\n"
            "    return Bindings(op, p, files, versions, %s, declared, project)\n"
            % (BINDINGS_PARAMS, argument))


DIRECT_ENCODE = _bindings_return("digest(encode([template, op, versions]))")
CHAINED_STAMP_BYTES = _bindings_return("digest(stamp_bytes(encode([template, op, versions])))")
ENCODED_CHAIN = _bindings_return("digest(encode([template, op, versions]).encode())")
DRIFTED_LIST = _bindings_return("digest(stamp_bytes(encode([template, op, versions, stamp])))")
REORDERED_DIGEST = ("def bindings(%s):\n"
                    "    return Bindings(op, p, files, versions, declared,\n"
                    "                    digest(stamp_bytes(encode([template, op, versions]))), project)\n"
                    % (BINDINGS_PARAMS,))


def _run_stamp_guard(source):
    """Run the real stamp-guard matcher against a synthetic bindings() return."""
    original = inspect.getsource

    def synthetic(obj):
        return source if obj is project_planner else original(obj)

    inspect.getsource = synthetic
    try:
        case = stamp_guard.BindingsStampGuard(
            "test_stamp_digest_reads_exactly_template_op_and_versions")
        case.test_stamp_digest_reads_exactly_template_op_and_versions()
    finally:
        inspect.getsource = original


class StampGuardRelaxationPin(unittest.TestCase):
    """C5: the relaxation widens only the chain shape and keeps every pin."""

    def test_relaxed_guard_accepts_direct_and_single_argument_chains(self):
        for source in (DIRECT_ENCODE, CHAINED_STAMP_BYTES, ENCODED_CHAIN):
            _run_stamp_guard(source)

    def test_relaxed_guard_still_rejects_list_drift(self):
        with self.assertRaises(AssertionError):
            _run_stamp_guard(DRIFTED_LIST)

    def test_relaxed_guard_still_rejects_return_position_reorder(self):
        with self.assertRaises(AssertionError):
            _run_stamp_guard(REORDERED_DIGEST)

    def test_sibling_stamp_guard_cases_survive_the_relaxation(self):
        source = GUARD_FILE.read_text(encoding="utf-8")
        self.assertIn("def test_stamp_digest_reads_exactly_template_op_and_versions", source)
        self.assertIn("def test_positions_and_call_sites_keep_op_p_files_versions_stamp", source)
        self.assertIn("def test_bindings_return_keeps_all_seven_positions", source)
        self.assertIn("node.value.slice.upper.value, 5", source)
        self.assertIn('["op", "p", "files", "versions", "stamp"]', source)


if __name__ == "__main__":
    unittest.main()
