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

    def test_tracker_sentence_region_stays_diagnostic_free(self):
        """Criterion c6: the reworded lines stay ruff/mypy clean inside the pinned region."""
        import subprocess
        import sys
        text = _GATEWAY.read_text(encoding="utf-8")
        start = text.find(_TRACKER_OPENING)
        self.assertNotEqual(start, -1, "tracker sentence missing from " + str(_GATEWAY))
        end = text.find('else ""', start)
        self.assertNotEqual(end, -1, 'tracker conditional not closed by else ""')
        words = " ".join(text[start:end + len('else ""')].replace('"', " ").split())
        self.assertIn("closed", words, "pool-window wording must stay pinned before the checks run")
        self.assertIn("window", words, "pool-window wording must stay pinned before the checks run")
        for cmd in ([sys.executable, "-m", "ruff", "check", str(_GATEWAY)],
                    [sys.executable, "-m", "mypy", str(_GATEWAY)]):
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gateway_scanning_sensor_modules_stay_green_in_the_full_suite(self):
        """Criterion c7: the gateway-scanning sensor set inside the full unfiltered suite stays green,
        and this case fails on its own assertion when gateway.py reverts to the removed open-only claim."""
        import os
        import subprocess
        import sys
        # Discriminating revert-leg pin: the base sentence repeats "look for other open issues" and
        # never names the dedupe pool, so the reverted implementation fails here, before the nested
        # sensor subrun — green on both legs — can mask the guard.
        text = _GATEWAY.read_text(encoding="utf-8")
        self.assertNotIn("look for other open issues", text,
                         "tracker sentence reverted to the open-only claim this change removes")
        self.assertIn("searches the dedupe", text,
                      "tracker sentence must name the dedupe pool the search_issues tool searches")
        if os.environ.get("_GATEWAY_SENSOR_SUBRUN"):
            self.skipTest("nested sensor subrun")
        env = dict(os.environ, PYTHONPATH="src", _GATEWAY_SENSOR_SUBRUN="1")
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "tests.sofa.test_gateway_contract_text_guard",
             "tests.sofa.test_research_branch_agreement"],
            capture_output=True, text=True, check=False, env=env,
            cwd=str(pathlib.Path(__file__).resolve().parents[2]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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
