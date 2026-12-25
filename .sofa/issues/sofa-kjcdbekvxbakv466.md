---
schema: 1
id: sofa-kjcdbekvxbakv466
title: Make check_verification enforce one strict contract instead of two divergent
  calling conventions
type: chore
created: '2026-12-25T06:11:23Z'
author: sofa
source: null
external_ref: sofa:quality-review:feaa4269920b659306c71371cc454e47
links:
- type: duplicates
  target: sofa-ylufrocrrnglgyn6
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: The same verification decision has two caller-visible strategies controlled by which argument slot is used, with different refusal and strictness behavior.
Expected: One strict verification contract for all callers, with a compatibility adapter at the boundary if legacy callers must remain; normalize inputs first, then perform one identical validation and error-reporting path.
Evidence: Signature is `check_verification(output, defined, records=None, *, executions=None)`. The observations record `legacy = not isinstance(defined, dict)`, a strict path when keyword `executions` is supplied, and comments saying the positional slot exists so an existing three-argument call keeps working and an older positional caller sees a contradiction as `False` instead of a raised refusal. Existing tests also inspect `ACCEPTS_RECORDS` to branch between old and new behavior.
Suggested change: Collapse the two paths behind a single strict verifier. If backward compatibility is required, expose a separate adapter that converts legacy calls and documents the weaker behavior, rather than branching inside the core verifier.
Impact: high · Effort: m · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_verify_parser_guard` and add a test asserting that positional and keyword record inputs produce identical strict outcomes for a contradicted pass.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_verify_parser_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`check_verification` accepts the same run-record information through a positional `records` parameter and a keyword-only `executions` parameter, but these paths have different semantics: the legacy positional path returns `False` for contradictions while the strict path raises `Refused`, and the legacy path also skips kind checks when `defined` is not a dict. The docstring explicitly preserves two caller populations with different expected behavior. A caller using the positional path can therefore receive weaker checking for the same safety-critical verdict.
Finding key: check-verification-dual-contract
