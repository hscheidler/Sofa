---
schema: 1
id: sofa-525i6ktqmsumgq62
title: Extract duplicated git worktree and completion test scaffolds in runner tests
type: chore
created: '2026-12-20T05:41:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:a7eea6529fc31ef26f6cc1724544bd24
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: tests/sofa/test_runner.py:WorktreeTests/SnapshotBranchTests/AccountingTests._completion helpers
Observed: Local git(*args) and repo bootstrap are copied across WorktreeTests and SnapshotBranchTests; four _completion tests repeat the same admit/infer/replies scaffold.
Expected: Shared fixture builders create repos/worktrees and completion runs once, with scenario parameters, and each test asserts only its own behavior.
Evidence: test-structure observations: test-code duplication at tests/sofa/test_runner.py:WorktreeTests and SnapshotBranchTests git/repo fixture; test-code duplication across AccountingTests.test_a_leaked_tool_call_in_the_final_answer_is_reasked_once and three sibling _completion tests.
Suggested change: Extract reusable repo/worktree and completion-run helpers and migrate duplicated fixtures to them.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_runner -v
Affected paths: tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Runner tests copy the same git worktree/repo bootstrap and completion-run scaffold across classes and siblings, making test changes expensive and easy to drift.
Finding key: runner-test-fixture-duplication
