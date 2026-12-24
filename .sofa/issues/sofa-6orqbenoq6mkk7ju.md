---
schema: 1
id: sofa-6orqbenoq6mkk7ju
title: Scoring versioning and compatibility contract is undocumented
type: chore
created: '2026-12-23T10:45:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:72cb05ae6a16884ae49b362b53a759db
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality.py:SCORING_VERSION
Observed: Consumers and maintainers must infer the scoring compatibility contract from behavior and tests instead of documentation.
Expected: Document what belongs to the scoring basis, when to increment `SCORING_VERSION`, and which numeric comparisons consumers must suppress when versions or weights differ.
Evidence: `SCORING_VERSION = 1` is defined, snapshots include a `scoring` object with `version` and `family_weights`, and `tests/sofa/test_quality_html.py:RenderHtmlTests.test_incompatible_scoring_keeps_presence_changes_but_warns_about_numeric_deltas` asserts that the report shows "Scoring basis changed" and "not comparable" when versions differ. The module docstring contains no versioning or compatibility rule.
Suggested change: Add a scoring contract section to the module docstring or a sibling design note describing version bump rules and compatibility behavior for snapshots and reports.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: grep -n "SCORING_VERSION\|scoring\|Scoring basis changed" src/sofa/quality.py tests/sofa/test_quality_html.py; python -m unittest tests.sofa.test_quality_html.RenderHtmlTests.test_incompatible_scoring_keeps_presence_changes_but_warns_about_numeric_deltas
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The snapshot carries a scoring version and family weights, and the HTML renderer explicitly detects and warns on incompatible scoring bases, but the module never documents what constitutes the scoring basis, when `SCORING_VERSION` must be bumped, or what consumers should do with incompatible snapshots. A weight or normalization change can silently break trend comparisons.
Finding key: quality-doc-scoring-version
