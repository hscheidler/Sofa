---
schema: 1
id: sofa-fbc5ad2b4b64eecdc6f55fb6e1416f39
title: Split eager quality scan test and label assertions
type: task
created: '2026-12-23T20:20:16Z'
author: sofa
source: null
external_ref: sofa:task:sofa-fbc5ad2b4b64eecdc6f55fb6e1416f39
links:
- type: parent-child
  target: sofa-xugtqqxffznnb2ya
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: tests/sofa/test_quality.py:QualityScanTests.test_scan_scores_components_relative_to_the_project
Observed: Scoring, filesystem state, statistics and report rendering are verified together without assertion messages, making regressions harder to diagnose.
Expected: Focused tests per behavior with clear assertion messages or subTest labels.
Evidence: One method calls `quality.scan_project`, then asserts component statuses, implementation raw-density ordering, score/rank values, absence of `.sofa/issues`, `statistics_for_review` area ordering, Markdown report text and HTML report text—at least ten unlabeled assertions. Similar eager multi-check patterns appear in `QualityCliTests.test_cli_scan_and_report_run_on_demand`.
Suggested change: Split into focused tests for scoring/ranking, no-issue-filing side effect, statistics ordering and report rendering; add messages to value assertions where comparisons are non-obvious.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_quality.QualityScanTests` after splitting; intentionally break each behavior and confirm the failure localizes to one test.
Affected paths: tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A single quality scan test exercises scoring, filesystem side effects, statistics ordering and both Markdown and HTML reporting with many unlabeled assertions. Failures do not clearly locate which behavior changed, and unrelated features are coupled in one test.
Finding key: quality-test-eager

Pinned intake evidence: {"expected":"Focused tests per behavior with clear assertion messages or subTest labels.","location":"tests/sofa/test_quality.py:QualityScanTests.test_scan_scores_components_relative_to_the_project","observed":"Scoring, filesystem state, statistics and report rendering are verified together without assertion messages, making regressions harder to diagnose.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"A single quality scan test exercises scoring, filesystem side effects, statistics ordering and both Markdown and HTML reporting with many unlabeled assertions. Failures do not clearly locate which behavior changed, and unrelated features are coupled in one test.","sensor":"`python -m unittest tests.sofa.test_quality.QualityScanTests` after splitting; intentionally break each behavior and confirm the failure localizes to one test."}
