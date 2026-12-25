---
schema: 1
id: sofa-etvga73qdz7vzhx3
title: Replay determinism test conditionally skips its strongest contract check
type: chore
created: '2026-12-25T06:08:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:3f9f26899bd1dacc853e39672ebec91b
links:
- type: duplicates
  target: sofa-tkz252yeykbckwbp
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_accept_replay.py:_candidate_checks_has_new_contract
Observed: Pass/fail depends on an undeclared internal shape of another module, and the regression assertion can be skipped or trip on a comment/docstring rather than on whether accept parses candidate artifacts.
Expected: The test should directly exercise acceptance with candidate check reports and assert the observable result, independent of module introspection or source wording.
Evidence: _candidate_checks_has_new_contract enumerates dir(candidate_checks), subtracts a hard-coded base name set, and returns True for any extra module-local callable/type. The caller then checks whether delivery.py source contains forbidden artifact names such as unit-inventory.xml and manifest.json.
Suggested change: Replace reflection and source-string assertions with a direct behavioral test that builds candidate check evidence through the public candidate_checks API, runs Delivery.accept, and asserts deterministic acceptance/refusal and stored evidence.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Rename an unrelated helper in candidate_checks (keeping public behavior) and run test_identical_acceptance_replay_is_deterministic_and_keeps_one_record; it should remain green. Remove the observable artifact-parsing guard and the behavioral test should fail.
Affected paths: tests/sofa/test_delivery_accept_replay.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The replay test introspects candidate_checks internals to decide whether the new contract exists, then conditionally asserts against delivery.py source text. If the contract is absent or renamed, the strongest assertion silently does not run; if it runs, it is still a source-text proxy rather than behavior.
Finding key: candidate-contract-reflection-skip
