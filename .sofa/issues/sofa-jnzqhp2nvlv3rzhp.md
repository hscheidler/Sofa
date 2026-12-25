---
schema: 1
id: sofa-jnzqhp2nvlv3rzhp
title: Compiled delivery conformance test is non-hermetic and monolithic
type: chore
created: '2026-12-25T06:08:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:bbfc47dce16f1dcfdb721b7cd5c2b1e3
links:
- type: duplicates
  target: sofa-e5huz4kg524c7awg
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge
Observed: Running from a different CWD fails before exercising delivery, running from the repository root leaves evidence artifacts in the checkout, and one failure does not identify which of many behaviors regressed.
Expected: Tests should copy or generate fixtures inside a per-test temp directory, keep all outputs contained, avoid repository-relative external files, and split independent behaviors into focused cases.
Evidence: The test reads bundles = json.loads(Path("fixture.json").read_text()), creates TemporaryDirectory(dir="/var/tmp"), and later writes delivery-evidence.json and review-evidence.json; the smell record notes a single 200+ line test with over 40 assertions and no assertions on the evidence writes. It also relies on git, cmake, fork/SIGSTOP timing.
Suggested change: Move fixture construction into test helpers under TemporaryDirectory, write evidence under the temp tree, and split claim/checks/review/rework/merge/limit behaviors into separate test cases sharing a setup helper.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Run the conformance test from a temporary working directory containing no fixture.json; it should still pass using an in-test generated/copied fixture. After a run on the repo root, git status should show no evidence files.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The main compiled delivery scenario depends on CWD fixture.json, writes evidence files into the caller's CWD, uses /var/tmp and a 200-line single scenario with many assertions. It is environment-sensitive, pollutes the checkout, and makes failures hard to localize.
Finding key: conformance-cwd-monolith
