---
schema: 1
id: sofa-6vzkkzpovmtpamzd
title: publish is a non-atomic check-then-act over ledger state and store projection
type: chore
created: '2026-12-20T04:20:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:76adfdbb24150e694ed658333922e9a2
links:
- type: blocks
  target: sofa-75xkummma3qqz4qz
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component runner · component level
Location: src/sofa/runner.py:publish
Observed: The state check and the state transition are separated by external side effects. A retry or concurrent caller can duplicate projection or trace publication, and a failure after projection leaves an unrecoverable `"publishing"` run unless every side effect is idempotent.
Expected: Exactly one publisher should win the run and project it once. The ledger should expose an atomic claim (`UPDATE ... WHERE state='publishing'`) or the projection should be idempotent and keyed by run id, with a recovery path that republishes safely.
Evidence: `row = ledger.get(run); if row["state"] == "done": return; if row["state"] != "publishing": raise Refused(...); ... traces.publish(row, ledger.usage(run)); store.project_step(*args); ledger.published(run)`. No lock, conditional update, idempotency key or transaction spans the side effects.
Suggested change: Add a ledger claim/complete protocol (for example `ledger.claim_publish(run)` returning success only once) or make `store.project_step` and `traces.publish` idempotent by run id, and reorder so the durable state transition cannot leave duplicate side effects.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test with a fake ledger whose `published()` raises after `store.project_step`; call `publish()` twice and assert `project_step`/`traces.publish` are not duplicated. Add a concurrent-call test with a fake ledger exposing the same `publishing` row to both callers.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`publish()` reads the run row, checks `state == "publishing"`, then performs `traces.publish`, `store.project_step` and finally `ledger.published(run)`. There is no atomic claim transition. Two concurrent publishers can both observe `"publishing"` and both project the same run; a crash or failure between `store.project_step` and `ledger.published` leaves the run in `"publishing"`, so a retry repeats the trace/store side effects.
Finding key: runner-publish-nonatomic
