---
schema: 1
id: sofa-hd3x7mtnmd534smt
title: Tie absent-block names to their 'unbound' and 'unimplemented' clauses
type: chore
created: '2026-12-23T10:48:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:16be73f8db603bd2e83d466cacfd1180
links:
- type: duplicates
  target: sofa-pfeesxhzpgmcs4t5
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component quality · component level
Location: tests/sofa/test_absent_block_quality_scans_guard.py:AbsentEntryQualityScansGuard
Observed: Guard assertions do not establish that each quality scan name is in an unbound clause or each quality step is in an unimplemented clause.
Expected: Each required quality scan name is asserted as declared-but-unbound and each required step as unimplemented within the same entry or clause.
Evidence: `test_absent_entry_names_quality_scans_declared_but_unbound` checks `for name in QUALITY_SCANS + HISTORICAL: self.assertIn(name, text)` and then `self.assertIn("unbound", text)` once. `test_absent_entry_names_the_unimplemented_quality_steps` does the same for `QUALITY_STEPS` plus the token `unimplemented`, without checking where each name appears.
Suggested change: Parse the absent entries or assert per-name clause matches with a regex such as name followed by `unbound`/`unimplemented` in the same sentence, rather than checking a global token once.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Mutate `config/process/process.sofa.yaml` so `unbound`/`unimplemented` appears only next to unrelated names; the guard should fail. Run `python -m unittest tests.sofa.test_absent_block_quality_scans_guard`.
Affected paths: tests/sofa/test_absent_block_quality_scans_guard.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The guard verifies only that each quality scan or step name occurs somewhere in the joined absent text and that the words `unbound` or `unimplemented` occur somewhere in that document. A rewrite that names the scans in one paragraph and makes the unbound/unimplemented claim about unrelated items would still pass. Assert clause-level association for each name.
Finding key: absent-guard-clause-binding
