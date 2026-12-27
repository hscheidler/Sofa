---
schema: 1
id: sofa-s3fwfcmflubwy36d
title: records guard documentation misstates check_verification contract and overstates
  regression protection
type: chore
created: '2026-12-25T06:34:45Z'
author: sofa
source: null
external_ref: sofa:quality-review:6f847334a90fe15031f1315ee469a0d9
links:
- type: duplicates
  target: sofa-rkhlujsq6gyncqg6
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: tests/sofa/test_delivery_records.py:module docstring and ACCEPTS_RECORDS
Observed: The docstring names the wrong parameter shape and promises a failing guard while the conditional path can pass by exercising pre-change behavior.
Expected: The docstring states the implemented `records`/`executions` contract and compatibility rule, and the guard either fails unconditionally when records support is removed or clearly separates legacy compatibility assertions from the new contract guard.
Evidence: Docstring: "The change adds a keyword argument ``records`` to ``check_verification``" and "so the guards are green before the change and still fail a wrong change to either surface." Code sets `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` and `VerifyRecords` branches; the observed `test_pass_contradicted_by_nonzero_exit` asserts `assertTrue(check_verification(out, {"c1"}))` when `ACCEPTS_RECORDS` is false. The documented public signature in delivery.py is `check_verification(output, defined, records=None, *, executions=None)`.
Suggested change: Update the test module docstring to the actual `records` positional/`executions` keyword contract and remove the `ACCEPTS_RECORDS` conditional from the new-contract guards (or split legacy compatibility into explicitly named tests).
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_delivery_records -v` should fail when `records` support is removed rather than taking the else branch; `python -c "import inspect; from sofa.delivery import check_verification; print(inspect.signature(check_verification))"` shows the actual signature.
Affected paths: tests/sofa/test_delivery_records.py, src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The test module docstring claims the change adds a keyword argument `records` and that the guards fail a wrong change, but the tests gate on signature presence and assert old behavior when `records` is absent. The actual `check_verification` interface also exposes `records` positionally and the strict path through keyword-only `executions`, so the documentation does not match the implemented contract.
Finding key: records-test-doc-contract
