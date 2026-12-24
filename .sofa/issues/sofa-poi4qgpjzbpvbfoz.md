---
schema: 1
id: sofa-poi4qgpjzbpvbfoz
title: Bound the forge refusal body read
type: chore
created: '2026-12-21T07:04:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:12394a097a8abdb7de7db93bec73e2bf
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/promote.py:refusal_body
Observed: The refusal body is fully materialized in memory without a cap.
Expected: Read at most a fixed bound (for example 64 KiB) and mark truncation; never allocate the full remote body.
Evidence: refusal_body does raw = exc.read() then returns raw.decode('utf-8','replace') if isinstance(raw, (bytes, bytearray)) else str(raw). No size limit or streaming is present.
Suggested change: Use read(REFUSAL_BODY_LIMIT) or stream and truncate, and include a truncation marker in the returned text.
Impact: low · Effort: s · Confidence: medium
Check/sensor: Add a unit test with an HTTPError whose read() returns more than the cap and assert refusal_body returns bounded, truncated text.
Affected paths: src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

promote.refusal_body reads the entire HTTPError body with exc.read() before decoding. A misbehaving or compromised forge response can be arbitrarily large, causing memory exhaustion in the merge step.
Finding key: promote-refusal-body-unbounded
