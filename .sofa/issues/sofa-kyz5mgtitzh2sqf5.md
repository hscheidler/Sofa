---
schema: 1
id: sofa-kyz5mgtitzh2sqf5
title: Stale comment above unreachable duplicate test-path block in _explicit_owner
type: chore
created: '2026-12-23T10:46:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:ef8e457d8e06be9588a42346b4adcd13
links:
- type: duplicates
  target: sofa-orc3fm6gezbjvvjy
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality.py:_explicit_owner
Observed: The comment documents an implementation intent that is not implemented below it, and the duplicate branch is dead code.
Expected: A single accurate comment explains the ownership precedence (path prefixes, mirrored tests and specificity), and only reachable ownership logic remains.
Evidence: Comment `# A component path prefix may include its mirrored test tree.` sits above the trailing duplicate block. The same `matches = [c for c in components if any(_matches(pattern, path) for pattern in c.get("test_paths") or [])]` appears earlier in the function with a specificity-based return; by the time the second block runs, the first branch has already returned or established no test-path match.
Suggested change: Remove the unreachable duplicate test-path block and replace the stale comment with a concise explanation of the actual precedence rule near the first match.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Review `_explicit_owner` branch coverage; run python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A comment explains that a component path prefix may include its mirrored test tree above a duplicated `test_paths` matching block that can never produce matches because the earlier `if test:` branch already ran the same comprehension. The comment describes behavior the code below cannot deliver and hides the actual ownership precedence.
Finding key: quality-explicit-owner-comment
