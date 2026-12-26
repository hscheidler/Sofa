---
schema: 1
id: sofa-jqat24h6drd6yspc
title: Pinned blob reading crashes on non-UTF-8 text and silently hides skipped bodies
type: chore
created: '2026-12-25T06:09:16Z'
author: sofa
source: null
external_ref: sofa:quality-review:8791aad9f8082c1065b2efe6c1d955ec
links:
- type: duplicates
  target: sofa-zg656h6f7hywuhp6
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:blob_text
Observed: A Latin-1 or other non-UTF-8 tracked source blob raises UnicodeDecodeError out of review packet construction; callers cannot tell whether a missing body was binary or too large.
Expected: Pinned-revision reads should decode with an explicit errors policy and report or consistently represent skipped/truncated bodies so review can proceed and callers can distinguish reasons.
Evidence: The recorded implementation decodes subprocess output with bare .decode() and source_bodies skips bodies over SOURCE_CHAR_LIMIT and non-text modes, with a missing key as the only signal. The review packet path calls source_bodies for diff-touched source paths.
Suggested change: Decode with an explicit UTF-8 replacement/errors policy (or return bytes with encoding metadata), and expose a structured result or skip reason for binary and oversized bodies instead of silently omitting keys.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Create a temp git repo containing a src file with invalid UTF-8 bytes and an oversized source file; call source_bodies/Delivery review preparation and assert no unhandled decode failure and that skip/truncation evidence is recorded.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py, tests/sofa/test_delivery_blob_text_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

blob_text decodes git cat-file output with a bare .decode(), and source_bodies silently omits bodies over SOURCE_CHAR_LIMIT or non-text modes. A tracked non-UTF-8 source file can abort review packet assembly, while oversized/binary omissions are indistinguishable to callers.
Finding key: blob-text-decode-skip
