---
schema: 1
id: sofa-2ht2c5dnx4uukbde
title: Avoid parsing pin JSON repeatedly and per-row across ledger methods
type: chore
created: '2026-12-24T06:36:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:4359aa7ee353b0dda23c7f8b91b2e614
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component ledger · function level
Location: src/diwan/__init__.py:Ledger.settle / begin_request / admit / defer_local_attempt / retire_local_attempt
Observed: Pin JSON is decoded inline at seven sites with repeated ad hoc key access and no shared decode/validation helper.
Expected: A single pin decode/accessor used by all ledger methods, keeping one definition of the stored field set and avoiding duplicate JSON parsing.
Evidence: Message-chain observation: `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", ...).fetchone()[0])` in settle, plus `json.loads(r["pin"])` in begin_request, admit, defer_local_attempt and two sites in retire_local_attempt; ~7 parse sites with no accessor.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: `grep -n "json.loads(" src/diwan/__init__.py` plus `python -m unittest tests.diwan tests.sofa.test_ledger_wedge_sweep`.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Pin documents are stored as JSON TEXT and re-parsed ad hoc at ~7 call sites inside methods that already hold a transaction. Each parse allocates a dict per row and each site re-implements the same field access (routes, allowance, classifier_slot, delivery_key), so hot loops such as reserved_with_pending/begin_request decode the same stored string repeatedly. Introduce one typed pin accessor (e.g. a small decode function or dataclass in the ledger) and reuse it instead of inline json.loads at each call site.
Finding key: pin-json-parsed-inline-seven-sites
