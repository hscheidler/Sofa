---
schema: 1
id: sofa-fri7g577ueklmhox
title: check_verification mixes False-return and Refused/KeyError failure modes and
  makes the records cross-check optional
type: chore
created: '2026-12-21T06:42:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:28ab54816f6c08aa2974bb01a96a27fe
links:
- type: blocks
  target: sofa-mtj4zut5m7wr3mbg
- type: duplicates
  target: sofa-nxk6pittrpc3scpe
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:check_verification, verification_unverifiable, review_result
Observed: The same call answers with False, Refused or KeyError depending on which input is wrong, and the contradiction check only runs when the caller remembers to pass records; the only contract test flips its expected polarity with the shipped signature, so it cannot report which contract was violated.
Expected: A single typed refusal with a named criterion for every rejected verdict (no KeyError leaks), and records as a required argument so no verification call can silently skip the executed-run cross-check.
Evidence: tests/sofa/test_delivery.py: `self.assertFalse(check_verification(verdict, {"a"}))` for an id in the reply versus `with self.assertRaises(Refused): check_verification(verdict, {"a", "b"})`; `with self.assertRaises((Refused, KeyError)): review_result({"review-behavior": {"probability": 1.0}}, ["review-behavior"])` accepts an internal KeyError as a legal outcome. tests/sofa/test_delivery_records.py: `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` then each of four cases asserts the opposite polarity per branch, and its docstring states "the two-argument call keeps today's result".
Suggested change: Return one result object (ok, reason, criterion ids) or raise Refused consistently for every rejection, validate the report shape before indexing it, and make records a required parameter at both the check-build/verify-done call sites and the signature.
Impact: high · Effort: m · Confidence: high
Check/sensor: Replace the ACCEPTS_RECORDS branching with fixed assertions: a reply with verdict "pass" on a criterion whose record is {status: executed, exit: 1} must be refused (raises Refused), a not-run record must leave the result unchanged, and a malformed report must raise Refused rather than KeyError; python -m unittest tests.sofa.test_delivery_records -v.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py, tests/sofa/test_delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Callers of the verification gate cannot rely on a single error contract: some rejected verdicts return False, some raise Refused, and a malformed report can surface as KeyError. In addition the new records keyword defaults to absent, which restores the pre-change laxer result, so any call site that forgets it silently accepts a verdict an executed run contradicts. Expected: one documented failure mode (a structured verdict result, or always a typed refusal naming the offending criterion/field) and records required at every verification call site (or an explicitly named opt-out).
Finding key: check-verification-failure-contract
