---
schema: 1
id: sofa-4kbhpofhmnaooo3y
title: Delivery parses other components' artifact file layouts without a declared
  interface
type: chore
created: '2026-12-21T06:36:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:676b8315896415178c65811f9abffde5
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:inventory, prove_guards, Delivery.accept
Observed: Delivery knows another component's file names and directory layout; there is no typed evidence object or declared boundary.
Expected: candidate_checks returns structured evidence (parsed inventory, manifest, proof counts) that delivery consumes, with the artifact layout private to candidate_checks.
Evidence: inventory() reads unit-inventory.xml from a run_checks report directory; accept() compares manifest.json contents to a stored dict and reuses checks_pass/run_checks output layout; prove_guards() reads unit-tests.log plus guard_probe counts from a proof directory; accept() also re-reads the same evidence by path both from memory (d[...]) and from disk.
Suggested change: Expose parsed evidence (inventory entries, manifest map, proof counts) from candidate_checks and have delivery accept()/prove_guards() take those objects instead of reading paths.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: grep -n 'unit-inventory.xml\|manifest.json\|unit-tests.log' src/sofa/delivery.py src/sofa/candidate_checks.py; python -m unittest tests.sofa.test_delivery
Affected paths: src/sofa/delivery.py, src/sofa/candidate_checks.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

inventory(), prove_guards() and accept() read candidate_checks-produced files (unit-inventory.xml, manifest.json, checks directories, unit-tests.log) by path convention and reuse its output layout. That contract is unstated, so a change to the checks component's artifact layout breaks delivery silently.
Finding key: artifact-layout-coupling
