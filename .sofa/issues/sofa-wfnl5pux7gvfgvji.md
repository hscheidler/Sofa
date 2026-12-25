---
schema: 1
id: sofa-wfnl5pux7gvfgvji
title: implement.py computes graph-derived constants at import from the on-disk profile
type: chore
created: '2026-12-21T06:36:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:776758e3e9070037aefd97cefffa7a1e
links:
- type: duplicates
  target: sofa-lhh4dlwjftggnpmp
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/implement.py:1 (module import-time constants)
Observed: Import-time I/O against config/profile; pure helpers (safe_path, apply_edits, touchpoint_path) cannot be exercised without a profile, and graph edits fail at import.
Expected: Graph-derived vocabularies resolved lazily (as _profile already is, via lru_cache) or injected, so the module imports without a deployment profile.
Evidence: _IMPLEMENT_STEPS = _graph_steps("implement"); ORDER = _IMPLEMENT_STEPS[:-1]; CURSORS = _IMPLEMENT_STEPS; MODEL = _model_steps("implement"); VALIDATE_MODEL = _model_steps("validate-and-merge"); VALIDATE_STEPS = frozenset(_graph_steps("validate-and-merge")). _model_steps' docstring records that an undefined step or missing 'mechanism' key 'surfaced as an unreadable import failure' / 'raised bare KeyError('mechanism') at import'.
Suggested change: Convert ORDER/MODEL/VALIDATE_MODEL/VALIDATE_STEPS into lazily cached accessors (same pattern as _profile) or constructor-injected values, and validate the graph when the worker is built rather than at module import.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -c 'import sofa.implement' with an unset/empty profile root; python -m unittest tests.sofa.test_delivery
Affected paths: src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

ORDER, CURSORS, MODEL, VALIDATE_MODEL and VALIDATE_STEPS are computed at module import from the project profile on disk, so the module and its pure helpers cannot be imported without a valid deployment profile. A profile defect surfaces as an unreadable import failure rather than a diagnosable error at the point of use.
Finding key: implement-import-time-profile
