---
schema: 1
id: sofa-pkrzbf2qm65qw2sp
title: Define encoding and omission semantics for blob_text and source_bodies
type: chore
created: '2026-12-25T06:27:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:cc8e4513991642720b06e89dedc5c44f
links:
- type: duplicates
  target: sofa-zg656h6f7hywuhp6
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:blob_text / files_at / source_bodies
Observed: Decoding is locale-dependent, and omitted source bodies have no reason/status; an invalid byte raises out of the packet path while oversized/binary bodies disappear silently.
Expected: Document a fixed UTF-8 decode policy (for example `utf-8`, with an explicit errors mode or typed decode error) and return or record per-path status so callers can distinguish absent, binary, too-large, and decode-failure cases.
Evidence: The observation records `blob_text` using a bare `.decode()` with no encoding/errors policy, while `source_bodies` skips bodies over SOURCE_CHAR_LIMIT and skips non-text modes; the missing key is the only indication of suppression. Existing tests in tests/sofa/test_delivery_sources.py and tests/sofa/test_delivery_blob_text_guard.py cover only ASCII/basic present-and-absent cases.
Suggested change: Specify a fixed UTF-8 decoding policy in blob_text and change source_bodies to return a structured/status-bearing result (or document and preserve omitted entries with reasons) rather than relying on missing keys.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: `python -m unittest tests.sofa.test_delivery_sources tests.sofa.test_delivery_blob_text_guard tests.sofa.test_delivery_blob_helper_guard`; add cases for non-UTF-8 bytes and an over-limit body asserting explicit status rather than silent key omission.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py, tests/sofa/test_delivery_blob_text_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

blob_text decodes git output with the platform-default decode policy, and source_bodies silently omits bodies that are too large or non-text, with absence from the returned mapping as the only signal. Callers cannot distinguish a missing path from an intentionally skipped binary/oversized body, and a non-UTF-8 file can fail the whole review packet instead of producing an explicit status.
Finding key: blob-source-body-contract
