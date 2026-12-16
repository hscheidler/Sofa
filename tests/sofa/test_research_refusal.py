"""Pins for the exact search_issues refusal messages: a caller must read which field and which rule."""

import json
import unittest
from pathlib import Path

from diwan import Refused

from sofa import research


def _tracker(matches=()):
    calls = []

    def tracker(query, **filters):
        calls.append((query, filters))
        return list(matches)

    tracker.calls = calls
    return tracker


def _call(tracker, **arguments):
    function = {"name": "search_issues", "arguments": json.dumps(arguments)}
    return research.search(tracker, function)


class SearchRefusalMessageTests(unittest.TestCase):
    # Every refusal in this class starts with the literal "invalid search_issues arguments"; the field and rule
    # that refused follow. Each case pins one clause of search() in src/sofa/research.py (query :76, closed :89,
    # closed_within_seconds :93, the empty-filter check :98) by the whole message, because a caller reads which
    # field and which rule broke, and no tracker call may
    # happen first.
    def test_query_refusals_carry_the_exact_search_issues_message(self):
        for query, expected in (
            ("   ", "invalid search_issues arguments: query empty after stripping"),
            ("x\0", "invalid search_issues arguments: query contains NUL"),
            ("x" * 2001, "invalid search_issues arguments: query over 2000 characters"),
        ):
            with self.subTest(query=query):
                tracker = _tracker()
                with self.assertRaises(Refused) as ctx:
                    _call(tracker, query=query, then_answer=True)
                self.assertEqual(str(ctx.exception), expected)
                self.assertEqual(tracker.calls, [])

    def test_closed_refusal_keeps_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, query="alarm", closed="both", then_answer=True)
        self.assertEqual(
            str(ctx.exception), "invalid search_issues arguments: closed must be only or exclude"
        )
        self.assertEqual(tracker.calls, [])

    def test_closed_within_seconds_refusals_keep_the_exact_message(self):
        for value, expected in (
            (True, "invalid search_issues arguments: closed_within_seconds "
                   "must be an integer"),
            (-1, "invalid search_issues arguments: closed_within_seconds "
                 "must be non-negative"),
        ):
            with self.subTest(value=value):
                tracker = _tracker()
                with self.assertRaises(Refused) as ctx:
                    _call(tracker, query="alarm", closed_within_seconds=value, then_answer=True)
                self.assertEqual(str(ctx.exception), expected)
                self.assertEqual(tracker.calls, [])

    def test_invalid_closed_within_seconds_values_keep_the_exact_message(self):
        for value, expected in (
            (-1, "invalid search_issues arguments: closed_within_seconds "
                 "must be non-negative"),
            (1.5, "invalid search_issues arguments: closed_within_seconds "
                  "must be an integer"),
        ):
            with self.subTest(value=value):
                tracker = _tracker()
                with self.assertRaises(Refused) as ctx:
                    _call(tracker, query="alarm", closed_within_seconds=value, then_answer=True)
                self.assertEqual(str(ctx.exception), expected)
                self.assertEqual(tracker.calls, [])

    def test_blank_query_without_any_filter_keeps_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, query="   ", then_answer=True)
        self.assertEqual(
            str(ctx.exception), "invalid search_issues arguments: query empty after stripping"
        )
        self.assertEqual(tracker.calls, [])

    def test_empty_filter_refusal_keeps_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, then_answer=True)
        self.assertEqual(
            str(ctx.exception), "invalid search_issues arguments: query empty after stripping"
        )
        self.assertEqual(tracker.calls, [])


class SearchRefusalArgsGuard(unittest.TestCase):
    """C3 guards, written from the recorded pre-change evidence, not from today's output: the three
    bad-argument cases recorded before the change (non-bool then_answer, blank path, blank label)
    refuse with the shared 'invalid search_issues arguments' prefix, then the clause's own rule text.
    Each case fails for the wrong change named in its guard entry: a dropped or reworded rule, or a
    raise site that drifts off the shared constant."""

    def test_a_non_bool_then_answer_is_refused_with_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, query="alarm", then_answer="true")
        self.assertEqual(
            str(ctx.exception), "invalid search_issues arguments: then_answer must be a boolean"
        )
        self.assertEqual(tracker.calls, [])

    def test_a_blank_path_is_refused_with_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, path="   ", then_answer=True)
        self.assertEqual(
            str(ctx.exception), "invalid search_issues arguments: path empty after stripping"
        )
        self.assertEqual(tracker.calls, [])

    def test_a_blank_label_is_refused_with_the_exact_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            _call(tracker, labels=["  "], then_answer=True)
        self.assertEqual(
            str(ctx.exception),
            "invalid search_issues arguments: labels element empty after stripping",
        )
        self.assertEqual(tracker.calls, [])


class SearchRefusalEnvelopeGuard(unittest.TestCase):
    """C3 valid case and the kept plan boundary: a valid call returns the documented
    {matches, total, truncated, window_seconds} envelope and passes then_answer through
    verbatim, refusing nothing."""

    def test_a_valid_call_returns_the_envelope_and_the_then_answer_flag(self):
        tracker = _tracker(matches=["row-1"])
        result, then_answer = _call(tracker, query="alarm", then_answer=True)
        self.assertEqual(set(result), {"matches", "total", "truncated", "window_seconds"})
        self.assertEqual(result["matches"], ["row-1"])
        self.assertEqual(result["total"], 1)
        self.assertFalse(result["truncated"])
        self.assertEqual(result["window_seconds"], 0)
        self.assertTrue(then_answer)
        result, then_answer = _call(tracker, query="alarm", then_answer=False)
        self.assertFalse(then_answer)
        self.assertEqual(tracker.calls, [("alarm", {}), ("alarm", {})])


class SearchRefusalBadJsonGuard(unittest.TestCase):
    """C3 bare-message case: arguments that are not JSON refuse with exactly the shared
    message, no rule suffix, and the tracker is never called."""

    def test_non_json_arguments_refuse_with_the_bare_shared_message(self):
        tracker = _tracker()
        with self.assertRaises(Refused) as ctx:
            research.search(tracker, {"name": "search_issues", "arguments": "not-json{"})
        self.assertEqual(str(ctx.exception), "invalid search_issues arguments")
        self.assertEqual(tracker.calls, [])


class SiblingValidatorBoundaryGuard(unittest.TestCase):
    """Kept boundary from the plan: the sibling read_memory and inspect_source validators keep
    their own documented refusal messages; the _SEARCH_ARGS extraction must not reach them."""

    def test_memory_call_keeps_its_own_refusal_message(self):
        args = {"then_answer": True, "key": "a", "link": "b"}
        with self.assertRaises(Refused) as ctx:
            research.memory_call(
                lambda **k: None,
                {"name": "read_memory", "arguments": json.dumps(args)},
            )
        self.assertEqual(str(ctx.exception), "invalid read_memory arguments")

    def test_inspect_source_keeps_its_own_refusal_message(self):
        args = {"command": "ls", "then_answer": True, "extra": 1}
        with self.assertRaises(Refused) as ctx:
            research.inspect(
                "fixture", {"name": "inspect_source", "arguments": json.dumps(args)}, 0
            )
        self.assertEqual(str(ctx.exception), "invalid inspect_source arguments")


class SearchArgsConstantGuard(unittest.TestCase):
    """C4 pin, read from the checked-in source rather than the imported module: the refusal
    prefix has exactly one definition and no raise site carries a literal copy, so a
    re-inlined message or a reworded constant fails here even when an installed or stale
    sofa.research would still answer the runtime probes."""

    def test_the_checked_in_source_keeps_one_definition_and_no_literal_raise(self):
        source = Path(__file__).resolve().parents[2] / "src/sofa/research.py"
        self.assertTrue(source.is_file(), "no src/sofa/research.py to pin the refusal constant")
        text = source.read_text(encoding="utf-8")
        # Quote-agnostic count: a re-inlined copy in either quote style must fail this pin, not only the
        # double-quoted form; the bare substring occurs once, in the single _SEARCH_ARGS definition.
        self.assertEqual(text.count("invalid search_issues arguments"), 1)
        self.assertIn('_SEARCH_ARGS = "invalid search_issues arguments"', text)
        self.assertNotIn('Refused("invalid search_issues arguments")', text)
        self.assertNotIn("Refused('invalid search_issues arguments')", text)
