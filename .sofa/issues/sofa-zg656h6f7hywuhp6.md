---
schema: 1
id: sofa-zg656h6f7hywuhp6
title: Harden untrusted repository blob decoding and silent source omission
type: chore
created: '2026-12-25T06:51:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:5ba749461a637083ee8ebd6b3c823f40
links:
- type: duplicates
  target: sofa-hyupub5afy2quzut
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/delivery.py:blob_text/source_bodies
Observed: Adversarial or malformed repository content can crash the review path or be omitted from the review packet without an explicit skip/truncation marker.
Expected: Repository blobs are handled as untrusted bytes with an explicit decoding policy, bounded per-file and aggregate size, and structured truncation/skip reasons so omitted source cannot silently weaken review evidence.
Evidence: Smell observation records bare `.decode()` in `blob_text` with no errors policy, and `source_bodies` silently skips non-text modes and bodies over `SOURCE_CHAR_LIMIT` with only a missing key as the signal. Existing tests (`tests/sofa/test_delivery_blob_text_guard.py`, `tests/sofa/test_delivery_sources.py`) cover only ASCII `b"hello\n"` and normal source files.
Suggested change: Decode with explicit encoding and controlled error handling, catch decode failures, enforce an aggregate source budget, and return explicit `skipped`/`truncated` metadata rather than omitting keys silently.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add tests to `tests/sofa/test_delivery_sources.py` and `tests/sofa/test_delivery_blob_text_guard.py` for invalid UTF-8, binary mode, and oversized blobs; run `python -m unittest tests.sofa.test_delivery_sources tests.sofa.test_delivery_blob_text_guard`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py, tests/sofa/test_delivery_blob_text_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Review-packet source retrieval treats repository blobs as trusted UTF-8 and silently drops bodies it cannot include. A non-UTF-8 or adversarial blob can raise out of review-packet construction, while oversized/binary bodies appear only as missing keys, so a reviewer cannot distinguish a genuinely absent file from a skipped one.
Finding key: delivery-untrusted-blob-decoding
