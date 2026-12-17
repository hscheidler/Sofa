"""Regression guard: non-JSON search_issues arguments raise Refused, not JSONDecodeError."""
import unittest

from diwan import Refused

from sofa.research import search


class SearchIssuesNonJsonArgumentsGuard(unittest.TestCase):
    def test_non_json_arguments_raise_refused(self):
        # Two arguments: search(tracker, function). Refused, never JSONDecodeError.
        with self.assertRaises(Refused) as caught:
            search(lambda q, **k: [], {"name": "search_issues", "arguments": "{not-json"})
        self.assertEqual(str(caught.exception), "invalid search_issues arguments")
