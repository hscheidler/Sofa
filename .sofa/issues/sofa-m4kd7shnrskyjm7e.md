---
schema: 1
id: sofa-m4kd7shnrskyjm7e
title: Validate snapshot schema and required fields on read
type: chore
created: '2026-12-23T10:35:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:9360d3911bcc1a1b47ff9a9fa3915319
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component quality · class level
Location: src/sofa/quality.py:_read_json / snapshot loading
Observed: A syntactically valid but truncated snapshot such as `{}`, a document missing `components`/`scan`, a wrong field type, or a future schema can be loaded as generic dict state; downstream report/delta/statistics code then crashes on missing keys or produces misleading comparisons instead of an explicit incompatible-format error.
Expected: Snapshot readers validate the schema version and required structure before use, raise `QualityError` for malformed documents, and either migrate known old versions or explicitly mark unsupported/incompatible snapshots.
Evidence: `_read_json` only raises on invalid JSON or when the top-level value is not a dict; `SCHEMA = 1` and `SCORING_VERSION = 1` are written by the scanner, while `test_quality_html.py` only exercises `scoring.version`/`family_weights` incompatibility. No snapshot key/type/schema validation is visible in the reader path.
Suggested change: Add a `_validate_snapshot` helper called by `_load_history`/latest/report readers: check schema version, required top-level keys, list/dict types and scoring envelope; reject unknown future schema and handle unsupported past versions explicitly.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add tests that place `{}` and `{"schema": 999}` in `heatmaps/` and `latest.json` and assert report/statistics paths raise a clear `QualityError` or emit an incompatibility warning; add a wrong-field-type case for `components`.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The generic JSON reader only verifies that the value is a dict. Snapshots carry `schema` and `scoring` versions and a nested shape that report, statistics and HTML consumers dereference, but malformed or unsupported snapshots are not visibly rejected with a clear durability error.
Finding key: quality-snapshot-schema-validation
