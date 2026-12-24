---
schema: 1
id: sofa-rabfciijpttqvdtk
title: Keep hidden metadata out of loaded snapshot dicts instead of injecting _snapshot_path
type: chore
created: '2026-12-23T10:39:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:b82920c3f03aa9ef41b076c8dc479ce3
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:_load_history
Observed: History entries carry a private key not part of the snapshot schema; consumers that do not call _strip_private see or re-serialize it, including into report/HTML inputs or a subsequent _save_snapshot.
Expected: History items expose path metadata alongside, not inside, the snapshot document (e.g. a (path, snapshot) pair or a small wrapper), so snapshot dicts remain schema-clean for every consumer.
Evidence: Smell evidence: `_load_history` injects `snapshot["_snapshot_path"] = path.name` into each loaded snapshot dict, and `_strip_private` removes keys starting with "_" before the document is treated as a snapshot.
Suggested change: Return (snapshot_path, snapshot) pairs or a lightweight HistoryEntry dataclass from _load_history, and delete _strip_private once no consumer relies on the synthetic key.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus a test asserting every snapshot returned by the history loader contains no key starting with "_".
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_load_history mutates each snapshot document loaded from disk by writing a private `_snapshot_path` key, and _strip_private exists to remove underscore-prefixed keys later. The public data contract for snapshot documents therefore contains an undocumented synthetic key that any consumer of history can observe or persist if it forgets to strip it.
Finding key: snapshot-history-private-key-leak
