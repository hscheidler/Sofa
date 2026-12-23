---
schema: 1
id: sofa-p3bmukc7vn2njv3d
title: Tighten absent-block guard to assert placement of names and tokens
type: chore
created: '2026-12-23T10:26:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:4699f8195493655ee0c84022007c3a9b
links:
- type: duplicates
  target: sofa-hd3x7mtnmd534smt
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component quality · component level
Location: tests/sofa/test_absent_block_quality_scans_guard.py:AbsentEntryQualityScansGuard
Observed: A config rewrite that names scans/steps in unrelated clauses and places `unbound`/`unimplemented` elsewhere still passes even if the scan/step classifications are wrong.
Expected: Each quality scan name is asserted in an unbound clause and each quality step name is asserted in an unimplemented clause, with per-name association rather than module-wide token presence.
Evidence: `test_absent_entry_names_quality_scans_declared_but_unbound` loops over `QUALITY_SCANS + HISTORICAL` and only calls `assertIn(name, text)` followed by one `assertIn("unbound", text)`. `test_absent_entry_names_the_unimplemented_quality_steps` similarly checks each name is present and then one `assertIn("unimplemented", text)` anywhere in the joined text.
Suggested change: Parse absent lines/clauses or assert per-name clause membership (for example, each scan name appears on a line containing `unbound` and each step name on a line containing `unimplemented`) instead of checking tokens anywhere in the joined text.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Edit config/process/process.sofa.yaml to move one quality scan or step name to an incorrect clause and verify the guard fails; run `python -m unittest tests.sofa.test_absent_block_quality_scans_guard`.
Affected paths: tests/sofa/test_absent_block_quality_scans_guard.py, config/process/process.sofa.yaml
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The guard for the absent entry only checks that each quality scan/step name appears somewhere in the joined absent text and that the tokens `unbound` and `unimplemented` appear somewhere. It does not verify that each scan is in an `unbound` clause or each step is in an `unimplemented` clause, so an unrelated rewrite can satisfy the guard while changing the meaning of the absent block.
Finding key: absent-guard-placement
