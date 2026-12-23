---
schema: 1
id: sofa-ygfqglkpshd2fla6
title: Break _load_or_discover_map into load, discover and persist phases
type: chore
created: '2026-12-23T10:51:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:8118112a39b0c0cf5a6d52ef30bac3b5
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: src/sofa/quality.py:_load_or_discover_map
Observed: Unrelated change drivers converge on one function and its control flow splits across fallback and persistence branches.
Expected: Separate load-existing, discover-new and persist/announce phases with a short orchestration function.
Evidence: One function loads and normalizes existing components.json, backfills residual files with _fill_unowned, parses memory notes, performs structural discovery, prompts and validates model grouping (_request_model_components, _validate_partition), accumulates warnings, writes JSON and announces components, with several early-return/except paths.
Suggested change: Extract `_load_existing_map` and `_discover_new_map`, then let _load_or_discover_map orchestrate loading-or-discovery and a single persistence/announcement step.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: `python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests`.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_load_or_discover_map handles existing-map validation, residual backfill, memory-note parsing, structural discovery, model grouping, warning accumulation, persistence and progress announcements. Any change to one phase requires editing the same long function.
Finding key: quality-load-discover-map
