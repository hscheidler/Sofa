---
schema: 1
id: sofa-ma4ygejib4nl7f2i
title: File a separate work item to repair the tests/sofa/test_promote.py loader…
type: chore
created: '2026-12-15T11:27:12Z'
author: sofa
source: null
external_ref: sofa:review-finding:b9c9ed8144923d72ef159af10d55f1633830e7a9d62bee58fae441c704b8ee97
links:
- type: discovered-from
  target: sofa-f2fc63d444d9b268d0b7fed54f9c5084
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-f2fc63d444d9b268d0b7fed54f9c5084 (pull request #193) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_promote.py (loader failure in test inventory, baseline and head)
scenario: Any change to the promote flow, including this one, needs its runtime surface (open_gate, review, escalation) executed by the suite.
expected: tests/sofa/test_promote.py loads and executes the promote path.
observed: The inventory records unittest.loader._FailedTest.tests.sofa.test_promote in the baseline as well as head, so the promote runtime path was unexecuted before this change and remains so; this diff did not cause it and the new guards partially compensate with mutation-proven source pins.
evidence: Test inventory entry unittest.loader._FailedTest.tests.sofa.test_promote; implementer handover notes the gap as pre-existing; guard evidence shows both C4 cases were proven by mutation instead of runtime execution.
suggested fix: File a separate work item to repair the tests/sofa/test_promote.py loader failure so the promote path executes; not part of this pull request.
