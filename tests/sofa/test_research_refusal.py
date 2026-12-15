"""Pins for the exact search_issues refusal messages: a caller must read which field and which rule."""

import json
import unittest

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
