---
schema: 1
id: sofa-sbdqeza5zkjh56tm
title: Replace source-text assertions with behavior tests for delivery wiring and
  revision reads
type: chore
created: '2026-12-25T06:37:09Z'
author: sofa
source: null
external_ref: sofa:quality-review:ea13cdba36e9a412175e0e7059002a79
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_records.py:CheckBuildRecords / AcceptWiring; tests/sofa/test_delivery_records_guards.py; tests/sofa/test_delivery_accept_receipts.py; tests/sofa/test_delivery_sources.py; tests/sofa/test_delivery_blob_helper_guard.py
Observed: The tests pin method text and literal counts rather than proving that check-build stores head-bound criterion records, verify-done forwards them, acceptance reaches the intended refusal/accept decision, or source bodies are read from the pinned revisions.
Expected: Behavioral tests should fail when a required call is removed, moved behind an unsatisfied guard, or made ineffective at runtime, while passing on harmless renames or formatting changes.
Evidence: `CheckBuildRecords` uses `inspect.getsource(Delivery._advance)` and regexes such as `run_criteria\(` and `criterion_records"\] = \{"head": head, "records":`; `test_delivery_records_guards.py` re-parses `_ADVANCE` with `_branch(...)` and regexes; `AcceptWiring` applies `re.sub(..., inspect.getsource(Delivery.accept))`; `test_delivery_sources.py` asserts `'context["base_sources"] = source_bodies(...)'` is present in `Delivery._advance`; `test_delivery_blob_helper_guard.py` asserts `source.count('"cat-file"') == 1`.
Suggested change: Extract focused behavior tests that call `Delivery._advance`/`Delivery.accept` or the relevant helpers with temporary state and git fixtures. Assert stored `criterion_records`, forwarded `records`, correct/park versus verify-quality routing, acceptance refusal state, and retrieved blob contents. Keep at most a small public-interface guard, not source-substring or literal-count assertions.
Impact: high · Effort: l · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_records_guards tests.sofa.test_delivery_accept_receipts tests.sofa.test_delivery_sources tests.sofa.test_delivery_blob_helper_guard`; then perform a semantic mutation such as deleting the `run_criteria` call from check-build or the `records=` forwarding in verify-done. The behavioral suite must fail, and a harmless local-variable rename must remain green.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_records_guards.py, tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_sources.py, tests/sofa/test_delivery_blob_helper_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several delivery safety guards inspect `inspect.getsource(...)` or count string literals instead of exercising the workflow and asserting durable state, return values, or refusals. These guards are brittle to harmless refactoring and can pass when the checked text appears in an unreachable or ineffective branch. The important invariants should be verified by driving the relevant transition or helper with a temporary repository, state, and ledger and asserting the observable side effects.
Finding key: delivery-source-text-wiring-guards
