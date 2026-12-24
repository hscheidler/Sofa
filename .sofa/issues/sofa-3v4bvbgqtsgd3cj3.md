---
schema: 1
id: sofa-3v4bvbgqtsgd3cj3
title: Make the snapshot document contract explicit (nullability, scoring compatibility)
  instead of defensive dict navigation
type: chore
created: '2026-12-23T10:39:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:bcda56468bbbc962e2d7a9581821f786
links:
- type: duplicates
  target: sofa-m4kd7shnrskyjm7e
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:_score_snapshot
Observed: Field presence and nullability are undocumented and re-derived at each consumer; a FAMILY_WEIGHTS edit without a SCORING_VERSION bump makes old and new densities compare as like-for-like; schema drift surfaces only at render time.
Expected: A versioned, validating snapshot schema (with nullability documented per field) and a compatibility rule that cannot be satisfied by changing weights without invalidating numeric deltas.
Evidence: Smell evidence in _delta_section/_trend_section: `(old.get("families") or {}).get(family).get("raw_density")` and `next((c for c in snap.get("components") or [] if c["id"] == cid), None)`. tests/sofa/test_quality_html.py snapshot()/component() hand-build the schema including `"raw_density": None` for not_applicable and `scoring or {"version": 1, "family_weights": ...}`; test_incompatible_scoring_keeps_presence_changes_but_warns_about_numeric_deltas shows compatibility is judged from that block. SCORING_VERSION = 1 and FAMILY_WEIGHTS are independent module constants.
Suggested change: Validate snapshots on load against a documented schema (required keys, nullable raw_density/relative_score), record a weights digest or bump SCORING_VERSION when FAMILY_WEIGHTS changes, and route renderers through accessor helpers rather than chained .get calls.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality_html tests.sofa.test_quality -v, plus a test that changes FAMILY_WEIGHTS while keeping SCORING_VERSION and asserts deltas are reported as not comparable.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality_html.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The snapshot document is an implicit dict schema assembled in _score_snapshot and consumed by the Markdown/HTML renderers and review statistics. Consumers navigate it defensively ((old.get("families") or {}).get(family).get("raw_density"), next((c for c in snap.get("components") or [] ...))) and tests rebuild the same 13-field component shape by hand. Numeric-delta compatibility is decided by comparing the `scoring` block, so changing FAMILY_WEIGHTS without bumping SCORING_VERSION silently keeps stale deltas 'comparable'.
Finding key: snapshot-schema-implicit-scoring-compat
