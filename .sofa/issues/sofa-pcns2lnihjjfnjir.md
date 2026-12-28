---
schema: 1
id: sofa-pcns2lnihjjfnjir
title: Batch pinned-revision blob reads instead of spawning git per file
type: chore
created: '2026-12-25T06:49:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:ac5a01713c3ea9e8a170f0c63d8cf0da
links:
- type: duplicates
  target: sofa-nddd7s33732lpfc7
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/delivery.py:source_bodies / blob_text
Observed: Each touched source file at base and head causes its own git subprocess and full-blob decode; large blobs are read before being skipped by the size cap.
Expected: One bounded batched git object read per revision, with oversized blobs rejected from size metadata before body materialization/decoding.
Evidence: tests/sofa/test_delivery_blob_helper_guard.py asserts source_bodies calls blob_text once per path and blob_text invokes subprocess.check_output(['git','-C',tree,'cat-file','blob',oid]); tests/sofa/test_delivery_sources.py pins context['base_sources'] = source_bodies(tree, d['base'], touched_src). The smell record for blob_text/source_bodies also notes source_bodies skips bodies over SOURCE_CHAR_LIMIT only after blob text retrieval and uses a bare decode.
Suggested change: Replace the per-path blob_text loop in source_bodies with a helper that runs one `git cat-file --batch` (or --batch-check then batched reads) for the requested OIDs, parses size/mode/body records, skips non-text or over-limit objects before decoding, and keeps blob_text as the single-excerpt path.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Extend tests/sofa/test_delivery_blob_helper_guard.py to call source_bodies with several paths under mocked subprocess.check_output and assert one git invocation; benchmark review-prepare/source_bodies on a 100-file diff against the current per-file implementation.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_blob_helper_guard.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The review-packet path reads source at base and head through source_bodies, which calls blob_text for each path and blob_text starts a separate `git cat-file blob` subprocess per object. For a change touching K src files this is O(K) process spawns per revision (2K for base+head), plus each blob is materialized/decoded before the source length limit can discard it. This adds avoidable latency and memory pressure to review-prepare on broad diffs. Use one `git cat-file --batch` stream per revision (or batch-check sizes first and read only accepted blobs) and enforce SOURCE_CHAR_LIMIT before decoding oversized objects.
Finding key: delivery-blob-reads-batching
