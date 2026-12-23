---
schema: 1
id: sofa-w2rahmcjiwvzj3zr
title: Return nonzero from quality_scan when scan_project records partial failures
type: chore
created: '2026-12-23T10:42:45Z'
author: sofa
source: null
external_ref: sofa:quality-review:f6a3c861656ce4105cbb5f743c39abf4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component quality · component level
Location: src/sofa/quality_scan.py:main; src/sofa/quality.py:scan_project
Observed: A scan with failed slices exits successfully; the only failure detail is free-text progress output on stdout.
Expected: Expose an overall scan outcome and make the CLI exit nonzero (or emit an explicit partial-result flag) when `scan.errors` is non-empty, unless the caller opts into partial results.
Evidence: `test_slice_failure_marks_component_provisional_not_clean` expects a normal return with `snapshot["scan"]["errors"]` and beta `status == "provisional"`; `quality_scan.main` does `scan_project(Path(root), progress=progress); return 0` without checking errors.
Suggested change: Have `scan_project` return/raise a structured outcome or add strict mode; in `quality_scan.main`, inspect `snapshot["scan"]["errors"]` and map partial failures to exit 1 with an error summary.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add a CLI integration test with a model_call that raises for one component; assert nonzero exit or machine-readable partial-failure status; currently exit is 0.
Affected paths: src/sofa/quality_scan.py, src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

scan_project catches per-slice model failures and returns a snapshot with scan.errors and provisional components, but quality_scan.py discards the returned snapshot and always returns 0. Scheduled/controller consumers therefore cannot detect partial scan failures or trigger retries/alerts.
Finding key: quality-scan-partial-failure-exit
