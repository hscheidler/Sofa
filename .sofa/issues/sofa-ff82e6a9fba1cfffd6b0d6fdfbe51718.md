---
schema: 1
id: sofa-ff82e6a9fba1cfffd6b0d6fdfbe51718
title: Make coverage-cell state an owned contract shared by scan and scoring
type: task
created: '2026-12-23T17:49:25Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ff82e6a9fba1cfffd6b0d6fdfbe51718
links:
- type: parent-child
  target: sofa-35usaxo75a7h6xtq
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component quality · component level
Location: src/sofa/quality.py:_scan_slices/_score_snapshot
Observed: Coverage state is an untyped mutable dict shared across two distant phases, with duplicated defaults and duplicated status/ratio derivation.
Expected: A single coverage record or helper owns fields, status transitions and ratio derivation; _scan_slices finalizes it and _score_snapshot consumes it without redeclaring fallback literals.
Evidence: Observed smell evidence: coverage cells created and mutated in place inside _scan_slices (keys files_total, files_inspected, lines_total, lines_inspected, status, truncated) are consumed directly by _score_snapshot, which re-declares the same literal dict as a fallback and re-derives status/ratios from the raw keys; both functions must be edited together when coverage bookkeeping changes. Coverage status is a bare string ('complete'/'partial'/'unscored'/'not_applicable') dispatched by string comparison.
Suggested change: Extract coverage helpers (new_coverage, finalize_coverage, coverage_ratio) or a small dataclass used by both _scan_slices and _score_snapshot; replace duplicated default dicts and string-status branches with that single API.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Unit test invoking _score_snapshot with missing/partial/complete coverage through the shared constructor, plus existing tests/sofa/test_quality.py:test_slice_failure_marks_component_provisional_not_clean covering partial failure.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Coverage cells are mutable dicts created and mutated inside _scan_slices and later interpreted directly by _score_snapshot, which re-declares the same literal default and re-derives status/ratios from raw keys. Status strings are bare values dispatched at several sites. This implicit shared schema can drift when coverage bookkeeping changes. Introduce one coverage record/constructor with finalization and ratio helpers used by both phases.
Finding key: quality-coverage-state-contract

Pinned intake evidence: {"expected":"A single coverage record or helper owns fields, status transitions and ratio derivation; _scan_slices finalizes it and _score_snapshot consumes it without redeclaring fallback literals.","location":"src/sofa/quality.py:_scan_slices/_score_snapshot","observed":"Coverage state is an untyped mutable dict shared across two distant phases, with duplicated defaults and duplicated status/ratio derivation.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"Coverage cells are mutable dicts created and mutated inside _scan_slices and later interpreted directly by _score_snapshot, which re-declares the same literal default and re-derives status/ratios from raw keys. Status strings are bare values dispatched at several sites. This implicit shared schema can drift when coverage bookkeeping changes. Introduce one coverage record/constructor with finalization and ratio helpers used by both phases.","sensor":"Unit test invoking _score_snapshot with missing/partial/complete coverage through the shared constructor, plus existing tests/sofa/test_quality.py:test_slice_failure_marks_component_provisional_not_clean covering partial failure."}
