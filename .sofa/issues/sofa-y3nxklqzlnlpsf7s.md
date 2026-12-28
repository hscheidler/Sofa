---
schema: 1
id: sofa-y3nxklqzlnlpsf7s
title: Give pinned blob reads one explicit decode and skip contract
type: chore
created: '2026-12-25T06:46:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:0720ffb8dee6bd336c5c29e703d7840c
links:
- type: duplicates
  target: sofa-nar4kawcwipppmue
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: src/sofa/delivery.py:blob_text/source_bodies
Observed: Non-UTF-8 blob data raises out of the review-packet path, and oversized or binary omissions are indistinguishable from files absent from the revision.
Expected: Decode failures and skipped bodies follow a documented, uniform error or skip contract with enough context for callers and tests.
Evidence: Review notes record blob_text decoding subprocess output with a bare `.decode()` and no encoding/errors policy, while source_bodies silently skips bodies over SOURCE_CHAR_LIMIT and non-text modes; the only signal is a missing dictionary key.
Suggested change: Decode with an explicit encoding and errors policy and return or raise a typed result; make source_bodies record why a body was skipped instead of dropping the key silently.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a unittest in tests/sofa/test_delivery_sources.py feeding invalid UTF-8 and oversized/binary blobs through mocked blob_text/source_bodies and asserting the controlled refusal or explicit omission reason.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

blob_text lets a bare decode raise on non-UTF-8 content, while source_bodies silently omits oversized or non-text blobs without a structured reason. A review packet can therefore crash on one repository and silently lose evidence on another; callers cannot distinguish an omitted body from an absent file. Choose one explicit policy, such as controlled refusal or skipped-with-reason, and apply it consistently.
Finding key: blob-read-error-contract
