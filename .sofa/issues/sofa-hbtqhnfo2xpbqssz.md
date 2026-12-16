---
schema: 1
id: sofa-hbtqhnfo2xpbqssz
title: 'File a separate work item: determine why each excluded test module fails to…'
type: chore
created: '2026-12-14T14:28:33Z'
author: sofa
source: null
external_ref: sofa:review-finding:20d7f5b699ea788c0149dade91133df130d0757584e09c65947b6c6c9b8a79dd
links:
- type: discovered-from
  target: sofa-d1bab6d1cc03bbf32d3f1809176d8d6e
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-d1bab6d1cc03bbf32d3f1809176d8d6e (pull request #144) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_dashboard.py:823 and the runner test inventory's unittest.loader._FailedTest entries (tests.sofa.test_dashboard, tests.sofa.test_runner, tests.sofa.test_storage, tests.sofa.test_report, tests.sofa.test_implement, and similar untouched modules)
scenario: Run the full unit suite in the runner environment: modules that fail to import are excluded from the run, so the guards they contain — including the widened metavar pin DashboardCliTests at tests/sofa/test_dashboard.py:823 that this change edits — never execute as sensors here.
expected: Every guarded module either imports and runs in the suite, or its exclusion is a documented, sanctioned discovery behavior; guards inside excluded modules are unavailable as executed evidence and edits inside them need inspection-only verification.
observed: Inventory records unittest.loader._FailedTest for many modules untouched by this change; the suite passed 693/693 with them excluded (baseline 689/689, delta +4 = the four new metavar cases, so the widened dashboard pin added no executing case). tests.sofa.test_suite_integrity and tests.sofa.test_checks guards indicate a custom discovery that names excluded modules rather than failing the suite, but the per-module causes are not recorded.
evidence: checks.unit-tests 693/693 exit 0 with the _FailedTest entries present in test_inventory; diff hunk tests/sofa/test_dashboard.py:823 (one string literal, syntactically valid, cannot itself break import); suite_integrity/discovery guard cases in the inventory.
suggested fix: File a separate work item: determine why each excluded test module fails to import in the runner environment and either restore importability or document the sanctioned exclusion list; until then, edits inside excluded modules are verified by inspection only.
