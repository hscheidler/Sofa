---
schema: 1
id: sofa-x3h26znoxlei2qxm
title: Correction round cap is counted by delivery and by the diwan ledger, with a
  TypeError fallback deciding between them
type: chore
created: '2026-12-21T06:37:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:3727d93fbdd63a871f757d9edfc77b59
links:
- type: duplicates
  target: sofa-j6zxo2bet7hwtr4b
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:Delivery.correct
Observed: The same round cap is evaluated in delivery (metadata round vs cap) and in the ledger (corrections table), with a TypeError/CorrectionLimit choice selecting the decider and cap_source recording which won.
Expected: A single authority owns the correction counter; recovery or a mismatched ledger state changes that authority deliberately, not as a side effect of an exception type.
Evidence: tests/sofa/test_delivery.py defines CountingLedger ('a round past the cap raises CorrectionLimit'), OrderingLedger ('a ledger that cannot order the string round label against the integer cap, so every call raises TypeError; this drives Delivery.correct's own cap fallback') and PermissiveLedger ('its counters are behind after a recovery, so the consult returns normally and delivery's local comparison decides; the durable entry must then name delivery as the decider'). Delivery.correct writes a history entry carrying cap_source.
Suggested change: Make the ledger the sole correction counter: Delivery.correct asks it and records the returned verdict, deleting the local int-vs-string fallback and the cap_source bookkeeping; if recovery can make ledger counters lag, repair them at recovery time instead of comparing locally.
Impact: medium · Effort: m · Confidence: high
Check/sensor: tests/sofa/test_delivery.py:DeliveryCorrectionPolicy and CorrectionBranches currently pin both branches; extend them so one ledger is authoritative and assert the non-owner path is unreachable (or that cap_source is always the owner) once the split is removed.
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py, tests/sofa/test_delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.correct keeps round/cap in the task metadata and also consults ledger.correction(item, round, cap); the outcome is decided by whichever side fails first, and the history records cap_source to say who decided. The tests exist because the two counters can disagree: CountingLedger raises CorrectionLimit past the cap, OrderingLedger cannot compare the string round label with the int cap so every call raises TypeError and delivery's local comparison takes over, and PermissiveLedger accepts a round delivery considers past the cap because its counters lag after a recovery. Two owners of one bound means the cap is enforced differently depending on call order and recovery state, and a bug in either counter is masked by the other. Expected: exactly one component owns the correction counter and the other is told the verdict; the local fallback is removed or made an explicit, documented authority split.
Finding key: correction-cap-dual-owner
