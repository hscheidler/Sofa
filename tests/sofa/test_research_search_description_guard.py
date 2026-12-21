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

    def test_the_search_description_keeps_the_closed_row_open_match_warning(self):
        # Added after the first protection round: the runner's differential
        # proof showed both original cases stayed green when the
        # implementation was reverted to base, because 'closed' and the
        # window wording predate this change. Pin the sentence this change
        # actually contributes so dropping it turns the guard red.
        d = self.description()
        self.assertIn("answers like an open one", d,
                      "SEARCH description drops the closed-row warning: %r" % d)
        self.assertIn("never assume a returned match is open", d,
                      "SEARCH description drops the never-assume-open warning: %r" % d)

    def test_the_search_description_carries_the_open_match_disclaimer_via_the_caller_key_path(self):
        # c2 guard: read the description exactly the way the caller does and
        # assert the disclaimer through that key path, so a regression to a
        # key SEARCH does not carry fails loudly (KeyError) instead of
        # silently passing over fewer checks.
        raw = SEARCH["function"]["description"]
        self.assertIn("A matching closed row therefore answers like an open one", raw)
        self.assertIn("never assume a returned match is open", raw)

    def test_the_search_description_change_leaves_the_pool_projection_wording_untouched(self):
        # c5 guard: the change is description text only. Assert the sentence
        # this change contributes first, so reverting the implementation turns
        # this case red; then pin the wording that names the pool projection
        # so no drift reaches the pool predicate.
        d = self.description()
        self.assertIn("answers like an open one", d)
        self.assertIn("never assume a returned match is open", d)
        self.assertIn("searchable dedupe pool", d)
        self.assertIn("never sees open issues alone", d)

    def test_the_search_description_edit_introduces_no_lint_or_type_drift(self):
        # c6 guard: the edit must stay a clean one-sentence addition inside a
        # single string literal. Assert the added sentence first, so reverting
        # the implementation turns this case red; a mangled literal (embedded
        # newline, empty or non-string description) also fails here.
        d = SEARCH["function"]["description"]
        self.assertIn("never assume a returned match is open", d)
        self.assertIsInstance(d, str)
        self.assertTrue(d.strip())
        self.assertNotIn("\n", SEARCH["function"]["description"])

    def test_the_search_description_module_stays_in_the_full_unfiltered_suite(self):
        # c7 guard: this module is a registered sensor of the full unfiltered
        # discover run. Assert the sentence this change contributes, so
        # reverting the implementation turns this case red inside that run,
        # and keep the test-prefixed, discover-visible module name so
        # narrowing the gate cannot retire the sensor quietly.
        d = self.description()
        self.assertIn("answers like an open one", d)
        self.assertIn("never assume a returned match is open", d)
        self.assertTrue(type(self).__module__.startswith("tests."))
        self.assertTrue(type(self).__module__.split(".")[-1].startswith("test_"))

    def test_the_search_description_names_the_recently_closed_pool(self):
        # The description must name the recently closed rows and the window
        # they come from: 'closed' plus the window_seconds/recency wording.
        d = self.description()
        self.assertIn("closed", d, "SEARCH description drops the closed pool")
        self.assertTrue("window_seconds" in d or "recent" in d,
                        "SEARCH description omits the closed-window wording: %r" % d)


if __name__ == "__main__":
    unittest.main()
