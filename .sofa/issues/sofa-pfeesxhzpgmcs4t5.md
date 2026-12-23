---
schema: 1
id: sofa-pfeesxhzpgmcs4t5
title: Guard test docstring promises clause-level checks its assertions do not enforce
type: chore
created: '2026-12-23T10:46:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:e57a48d4912396814fe16baa26d970dd
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: tests/sofa/test_absent_block_quality_scans_guard.py:AbsentEntryQualityScansGuard
Observed: A name moved to an unrelated absent entry still passes as long as the token appears anywhere in the joined text.
Expected: Tests verify each quality scan name is in an unbound clause and each quality step is in an unimplemented clause, or the docstring states the weaker guarantee actually enforced.
Evidence: Docstring: names must be "declared-but-unbound" and steps "unimplemented". `test_absent_entry_names_quality_scans_declared_but_unbound` does `for name in QUALITY_SCANS + HISTORICAL: self.assertIn(name, text)` then `self.assertIn("unbound", text)`; `test_absent_entry_names_the_unimplemented_quality_steps` similarly checks names and the single token `unimplemented`.
Suggested change: Strengthen assertions to locate each name inside the corresponding unbound/unimplemented sentence or bullet, or revise the module docstring and test names to match the weaker presence-only check.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Mutation check: move one QUALITY_SCANS name into an unrelated absent bullet while leaving another clause containing `unbound`; current guard still passes. Run python -m unittest tests.sofa.test_absent_block_quality_scans_guard.
Affected paths: tests/sofa/test_absent_block_quality_scans_guard.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The guard module docstring says quality scan names must be named as declared-but-unbound and compute/review steps as unimplemented. The tests only check that each name appears somewhere in the joined absent text and that the word `unbound` or `unimplemented` appears somewhere, so unrelated placement satisfies the guard. The documented guarantee is stronger than the enforced one.
Finding key: absent-guard-doc-assertions
