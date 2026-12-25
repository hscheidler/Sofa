---
schema: 1
id: sofa-l4hgje6tnqhud5yp
title: Make skipped or undecodable source bodies explicit instead of silently changing
  review evidence
type: chore
created: '2026-12-25T06:16:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:662e05b83c991b60b9f8d2e7fabd44af
links:
- type: duplicates
  target: sofa-pkrzbf2qm65qw2sp
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:blob_text / source_bodies
Observed: Resource-limit omission and decode failure are represented silently or as an exception rather than as explicit per-path evidence status.
Expected: Each requested path has an explicit result: a bounded text body or an omission reason such as missing, binary, too-large, or decode-error. Limits are reported to the caller so review evidence cannot be incomplete unnoticed.
Evidence: Recorded observation: blob_text decodes subprocess output with a bare .decode(); source_bodies skips bodies over SOURCE_CHAR_LIMIT and skips non-text modes, with a missing key as the only signal. Decode failure is not guarded and propagates from the review-packet path.
Suggested change: Decode with an explicit encoding and errors policy, and return structured source entries or a parallel omitted map carrying reason and size. Update the review packet to report omitted bodies rather than treating every missing key as absent.
Impact: medium · Effort: s · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_delivery_sources; add cases for a blob over SOURCE_CHAR_LIMIT, a binary/non-UTF-8 blob, and an absent path, asserting distinct explicit outcomes and no uncaught decode exception.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py, tests/sofa/test_delivery_blob_text_guard.py, tests/sofa/test_delivery_blob_helper_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

source_bodies silently drops bodies over SOURCE_CHAR_LIMIT and non-text entries, and blob_text uses a bare decode, so a non-UTF-8 changed file can abort the review packet while an oversized file simply disappears. Callers cannot distinguish a large file, a binary file, an absent path, or a decode failure, which makes the review evidence incomplete without an explicit resource-limit signal.
Finding key: delivery-source-bodies-silent-omission
