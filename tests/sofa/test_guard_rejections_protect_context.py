"""Pin the protect-tests context forwarding of refused guard records.

A refused guard record carries the head excerpt protection needs to re-declare a
stale mutation. Dropping ctx['guard_rejections'] made that rework blind while the
suite stayed green; this sensor fails if the key is removed or defaulted away.
"""

import unittest
from pathlib import Path

from sofa.implement import Worker


class ProtectContextGuardRejectionTests(unittest.TestCase):
    def protect_context(self, impl):
        w = Worker.__new__(Worker)
        w.git = lambda tree, *args: "HEAD0"
        w.sources = lambda tree, m: {}
        w.citation_gaps = lambda tree, m: {}
        w.test_files = lambda tree: []
        w.test_inventory = lambda tree: ["tests.sofa.test_x.Case"]
        w.test_inventory_revision = lambda tree: "REV0"
        task = {"id": "sofa-1", "title": "T", "description": "d"}
        m = {"done_criteria": [], "touchpoints": [], "impl": dict(impl, base="BASE0")}
        return w.context(task, m, "protect-tests", Path("."))

    def test_the_protect_tests_context_forwards_each_refused_guard_record(self):
        records = [{"criterion": "C8", "case": "stale_case", "reason": "stale-old",
                    "head_excerpt": "12: ctx['guard_rejections'] = impl.get('guard_rejections', [])"}]
        ctx = self.protect_context({"guard_rejections": records})
        self.assertIn("guard_rejections", ctx)
        self.assertEqual(ctx["guard_rejections"], records)
        self.assertEqual(ctx["guard_rejections"][0]["head_excerpt"], records[0]["head_excerpt"])

    def test_an_absent_rejection_list_is_forwarded_as_an_empty_list(self):
        ctx = self.protect_context({})
        self.assertIn("guard_rejections", ctx)
        self.assertEqual(ctx["guard_rejections"], [])


if __name__ == "__main__":
    unittest.main()
