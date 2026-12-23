---
schema: 1
id: sofa-etbikv5dnvklgl3b
title: quality module overview denies work-item filing and omits review flows
type: chore
created: '2026-12-23T10:45:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:25523aa491d489c511f75fe25446428e
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality.py:<module>
Observed: Module overview scopes the module as a scan-only artifact producer and explicitly claims no work-item filing, while the module also implements review runs that file issues.
Expected: The module overview accurately distinguishes the heatmap scan (no filing) from the review scans (which file refactoring issues) and states their side effects and ownership.
Evidence: Docstring: "It never files work items; the heatmap JSON is the artifact that later review scans read." However `src/sofa/quality_scan.py` imports `run_daily_review` and `run_project_review` and documents both `--review project` and `--review daily` as producing "refactoring issues"; `tests/sofa/test_quality.py` contains `ReviewHookupTests.test_project_review_files_fast_track_refactoring_issues_and_dedupes`.
Suggested change: Rewrite the module docstring to separate the heatmap scan from the project and daily review scans, listing which operations persist snapshots/reports and which file work items.
Impact: high · Effort: s · Confidence: high
Check/sensor: grep -n "never files work items\|run_project_review\|run_daily_review" src/sofa/quality.py src/sofa/quality_scan.py; python -m unittest tests.sofa.test_quality.ReviewHookupTests.test_project_review_files_fast_track_refactoring_issues_and_dedupes
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The module docstring describes only the monthly smell scan and explicitly states that it never files work items, but the same module exposes the project and daily review flows that file refactoring issues and define scheduler wiring. Maintainers and reviewers relying on the overview will misunderstand the module's side effects and boundaries.
Finding key: quality-doc-scope-filing
