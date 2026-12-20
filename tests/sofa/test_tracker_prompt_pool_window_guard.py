"""Guard: the injected tracker sentence must describe the dedupe pool, not claim open-only.

src/sofa/gateway.py injects the search_issues explanation into the research prompt
whenever a tracker is present; the tracker is non-None only when the step context
holds '_pool' (src/sofa/runner.py tracker_for). The pool behind that search covers
open issues and issues closed within the project window (src/sofa/research.py
SEARCH description), so the prompt sentence must say the same and never repeat an
open-only claim. Carries the description-text criterion of the dedupe-pool
alignment change (c5).
"""

import pathlib
import unittest

_GATEWAY = pathlib.Path(__file__).resolve().parents[2] / "src" / "sofa" / "gateway.py"
_TRACKER_OPENING = "The issue tracker is not in /source"


class TrackerPromptPoolWindowGuard(unittest.TestCase):
    """The tracker sentence names open coverage and the closed-within-window half."""

    def test_tracker_sentence_names_open_issues_and_closed_within_the_pool_window(self):
        text = _GATEWAY.read_text(encoding="utf-8")
        start = text.find(_TRACKER_OPENING)
        self.assertNotEqual(start, -1, "tracker sentence missing from " + str(_GATEWAY))
        end = text.find('else ""', start)
        self.assertNotEqual(end, -1, 'tracker conditional not closed by else ""')
        # A slice ending at the first character of `else ""` drops the `else` token, so the
        # capability-flag assertion below could never pass on any correct conditional: reach past it.
        words = " ".join(text[start:end + len('else ""')].replace('"', " ").split())
        self.assertIn("if tracker else", words,
                      "capability-flag conditional left the tracker sentence")
        self.assertIn("if memory is not None else", text,
                      "capability-flag conditional left the memory sentence")
        self.assertIn("open", words, "tracker sentence must still cover open issues")
        self.assertIn("closed", words,
                      "tracker sentence must say the search covers issues closed within the pool window")
        self.assertIn("window", words,
                      "tracker sentence must name the pool window for the closed half")


if __name__ == "__main__":
    unittest.main()
