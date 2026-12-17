"""Guard: the SEARCH description's main claim names the whole dedupe pool.

Task sofa-f86d4fa09fd6e110a4a61c376df1e367, criterion c1. The documented
contract: ``search_issues`` covers this tracker's dedupe pool -- open issues
plus issues closed within the recent window -- so the tool description the
caller reads must state that recently closed rows are searchable.
The reverted base wording ("Search this tracker's issues and return ...")
presents an open-only pool and names no closed-within-window rows in its
main claim, so this case is red against that wording and green once the
description names both halves of the pool.
"""

import unittest

from sofa.research import SEARCH


class SearchPoolClaimGuard(unittest.TestCase):
    """The SEARCH description states the pool is open issues plus recently closed rows."""

    def test_the_search_description_names_the_pool_open_plus_recently_closed(self):
        description = SEARCH["function"]["description"].lower()
        # Criterion c1: the description names closed-within-window rows and
        # carries no open-only claim. The pool sentence must name both halves;
        # the base wording omits it, and any open-only rewording drops it.
        self.assertIn(
            "open issues plus issues closed within",
            description,
            "SEARCH description must state the pool is open issues "
            "plus issues closed within the recent window",
        )


if __name__ == "__main__":
    unittest.main()
