---
schema: 1
id: sofa-hyupub5afy2quzut
title: Bound pinned blob reads and make review-source decoding non-fatal
type: chore
created: '2026-12-25T09:41:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:7026fe48f7d072056eaf2bf6022f95c9
links:
- type: duplicates
  target: sofa-nar4kawcwipppmue
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/delivery.py:blob_text / source_bodies
Observed: Unbounded git cat-file blob output is loaded and decoded before size/encoding handling; invalid UTF-8 raises out of the review-packet path.
Expected: Read at most a configured cap (or stream/truncate), decode explicitly as UTF-8 with replacement or catch UnicodeDecodeError, and return a distinguishable omission reason rather than crashing or exhausting memory.
Evidence: delivery.blob_text is the single git cat-file blob recipe exercised by tests/sofa/test_delivery_blob_helper_guard.py through delivery.subprocess.check_output; the recorded smell notes bare .decode() with no decode-failure guard, and source_bodies silently skipping bodies over SOURCE_CHAR_LIMIT only by omitting the key. Existing blob tests supply only ASCII b"hello\n".
Suggested change: Bound the git blob read before decode, use an explicit UTF-8 errors policy, and make source_bodies report why a body was omitted.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add/run a tests.sofa.test_delivery_blob_text_guard or test_delivery_sources case with a blob larger than SOURCE_CHAR_LIMIT and one containing invalid UTF-8; assert source_bodies returns bounded/missing body and does not raise.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

delivery.blob_text materializes a whole Git blob with subprocess.check_output and decodes it with a bare .decode(). source_bodies suppresses a body only after this materialization, so a contributor can commit a touched src/ file that is huge or invalid UTF-8 and make delivery's review-packet builder exhaust memory or raise instead of skipping the body.
Finding key: delivery-unbounded-blob-read
