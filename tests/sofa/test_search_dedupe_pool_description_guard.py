"""Guard: the SEARCH description names the tracker's dedupe pool.

Task sofa-f86d4fa09fd6e110a4a61c376df1e367, criterion c2. The documented
contract: ``search_issues`` covers this tracker's dedupe pool -- open issues
plus issues closed within the recent window -- so callers are told the
recently closed rows are searchable. The historical open-only wording
("Search the other open issues in this tracker") hides that pool; this case
is red against that wording and green once the description names the pool.
"""

import unittest

from sofa.research import SEARCH


class DedupePoolDescriptionGuard(unittest.TestCase):
    """The SEARCH description pins the dedupe-pool promise, not an open-only pool."""

    def test_the_search_description_names_the_dedupe_pool(self):
        description = SEARCH["function"]["description"].lower()
        self.assertIn("dedupe pool", description,
                      "SEARCH description must name the tracker's dedupe pool")
        self.assertNotIn("other open issues", description,
                         "SEARCH description must not sell an open-only pool")
        self.assertIn("closed", description,
                      "SEARCH description must keep recently closed rows searchable")


if __name__ == "__main__":
    unittest.main()
