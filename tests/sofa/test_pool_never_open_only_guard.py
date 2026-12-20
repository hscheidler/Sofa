"""Guard: the tracker prose states the dedupe pool is never open-only.

The pool is open issues plus issues closed within the pool window, so a model
reading the tracker as open-only would miss closed twins inside the window.
The search_issues tool description and the gateway research prompt state this
explicitly; the strengthened sentences landed with the never-open-only audit,
so a revert of either sentence loses the statement this task delivered.
"""
import unittest
from pathlib import Path

RESEARCH = Path(__file__).resolve().parents[2] / "src" / "sofa" / "research.py"
GATEWAY = Path(__file__).resolve().parents[2] / "src" / "sofa" / "gateway.py"


class SearchPoolNeverOpenOnlyGuard(unittest.TestCase):
    def test_the_search_description_states_the_pool_is_never_open_only(self):
        text = RESEARCH.read_text(encoding="utf-8")
        self.assertIn("The pool is open issues plus issues closed within the pool window", text)
        self.assertIn("a search never sees open issues alone", text)
        self.assertIn("a closed issue inside the pool window is searchable too", text)

    def test_the_tracker_prompt_states_the_pool_is_never_open_only(self):
        text = GATEWAY.read_text(encoding="utf-8")
        self.assertIn("The pool is never open-only", text)
        self.assertIn("a closed issue inside the pool window is searchable too", text)
