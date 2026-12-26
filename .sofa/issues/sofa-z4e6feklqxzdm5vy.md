---
schema: 1
id: sofa-z4e6feklqxzdm5vy
title: Record explicit per-path status when source_bodies skips or cannot decode a
  blob
type: chore
created: '2026-12-25T06:20:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:65844f0f8dfaea08e938c7c25fd60869
links:
- type: duplicates
  target: sofa-zg656h6f7hywuhp6
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:blob_text and source_bodies
Observed: Decode failures escape the packet path, while size/binary suppression is silent and cannot be audited from the review packet.
Expected: Each requested path yields either decoded text or an explicit status/reason (missing, binary, too-large, decode-error), with a deterministic truncation or hash marker where applicable; decode errors do not crash the packet unexpectedly.
Evidence: blob_text calls .decode() without an encoding/errors policy; source_bodies documents that it skips bodies over SOURCE_CHAR_LIMIT and skips non-text modes, and a missing key is the only indication that a body was suppressed.
Suggested change: Decode with an explicit encoding/errors policy and return a small per-path result object or status map so review-packet consumers can distinguish absent, binary, oversize and decode-failed bodies.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add tests.sofa.test_delivery_sources cases using a non-UTF-8 blob and a file over SOURCE_CHAR_LIMIT; assert deterministic packet entries with explicit statuses and no unexplained missing keys.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

blob_text decodes git output with a bare .decode(), while source_bodies silently omits paths whose body exceeds SOURCE_CHAR_LIMIT or is non-text and uses a missing dictionary key as the only signal. A non-UTF-8 blob can therefore abort review-packet assembly, and an oversized or binary file is indistinguishable from an absent file, leaving incomplete review evidence with no recorded reason.
Finding key: source-bodies-silent-skips
