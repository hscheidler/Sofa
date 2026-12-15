"""Guard for the documented SEARCH description contract.

``search_issues`` must cover the recently closed part of the tracker: the tool
description the caller reads through ``SEARCH["function"]["description"]``
must carry no open-only claim and must name the closed-within-window rows.
An earlier version of this guard read ``SEARCH["description"]``, a key the
dict does not carry, and failed on the lookup - red for the wrong reason.
Both cases read the description the way the caller does, through
``SEARCH["function"]["description"]``, so a red run can only mean wrong
wording, never a wrong key lookup.
"""

import unittest

from sofa.research import SEARCH


class SearchDescriptionContractGuard(unittest.TestCase):
    """The SEARCH description pins the documented closed-pool promise."""

    def description(self):
        return SEARCH["function"]["description"].lower()

    def test_the_search_description_carries_no_open_only_claim(self):
        # With closed=only the search returns closed rows inside the recent
        # window; a description selling only open issues ("Search the other
        # open issues in this tracker") hides that pool from callers.
        d = self.description()
        self.assertIn("closed", d, "SEARCH description drops the closed pool")
        # `assertIn("closed", d)` already holds above, so the old
        # `"open issues" not in d or "closed" in d` form was vacuously true
        # and could never go red. Pin the historical open-only sentence
        # ("Search the other open issues in this tracker") instead.
        self.assertNotIn("other open issues", d,
                         "SEARCH description claims an open-only pool: %r" % d)

    def test_the_search_description_names_the_recently_closed_pool(self):
        # The description must name the recently closed rows and the window
        # they come from: 'closed' plus the window_seconds/recency wording.
        d = self.description()
        self.assertIn("closed", d, "SEARCH description drops the closed pool")
        self.assertTrue("window_seconds" in d or "recent" in d,
                        "SEARCH description omits the closed-window wording: %r" % d)


if __name__ == "__main__":
    unittest.main()
