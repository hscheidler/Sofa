---
schema: 1
id: sofa-6ee0b1fbb03ef5e3224adb8b51c3f3f1
title: verify-done gates on criterion records without matching their stored head
type: task
created: '2026-12-21T08:44:49Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6ee0b1fbb03ef5e3224adb8b51c3f3f1
links:
- type: parent-child
  target: sofa-c2syapaalam3r53s
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery._advance (verify-done branch)
Observed: The stored criterion records carry a head, but the verify-done branch reads only the records value and passes it into check_verification without comparing its stored head to the current head.
Expected: verify-done either forwards records only when criterion_records["head"] equals the current head, or explicitly drops/re-runs/refuses stale records so a verdict cannot be contradicted by a prior revision's run.
Evidence: tests/sofa/test_delivery_records_guards.py asserts the produced code contains records = (d.get("criterion_records") or {}).get("records") followed by check_verification(out, defined, records=records), while the check-build assertion requires criterion_records"] = {"head": head, "records": ...}. The same file's accept guard requires d["verification"]["head"] == head, showing the binding convention exists elsewhere. The verify-done needle drops the stored head before the gate.
Suggested change: In the verify-done branch, compare criterion_records.get("head") with the current head before calling check_verification; treat mismatch as stale evidence and route to correct/park or re-run the executable criteria, and add the mismatch to the source guard.
Impact: high · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery_records_guards; add a test that sets criterion_records to {head: 'a'*40, records: ...} with current head 'b'*40 and asserts check_verification is not called with those records and that the step routes to correct or a clean refusal.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records_guards.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

check-build stores d["criterion_records"] with an explicit head, but verify-done forwards only the records list to check_verification. After a correction commits a new head, the task metadata can still contain records from the prior head, so a verify-done reply about the new revision is judged against stale executed results. accept applies d["verification"]["head"] == head, but the verify-done path does not apply the same binding.
Finding key: verify-done-stale-criterion-records

Pinned intake evidence: {"expected":"verify-done either forwards records only when criterion_records[\"head\"] equals the current head, or explicitly drops/re-runs/refuses stale records so a verdict cannot be contradicted by a prior revision's run.","location":"src/sofa/delivery.py:Delivery._advance (verify-done branch)","observed":"The stored criterion records carry a head, but the verify-done branch reads only the records value and passes it into check_verification without comparing its stored head to the current head.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"check-build stores d[\"criterion_records\"] with an explicit head, but verify-done forwards only the records list to check_verification. After a correction commits a new head, the task metadata can still contain records from the prior head, so a verify-done reply about the new revision is judged against stale executed results. accept applies d[\"verification\"][\"head\"] == head, but the verify-done path does not apply the same binding.","sensor":"python -m unittest tests.sofa.test_delivery_records_guards; add a test that sets criterion_records to {head: 'a'*40, records: ...} with current head 'b'*40 and asserts check_verification is not called with those records and that the step routes to correct or a clean refusal."}
