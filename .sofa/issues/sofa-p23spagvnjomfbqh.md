---
schema: 1
id: sofa-p23spagvnjomfbqh
title: 'File as its own item: an operator-confirmed change re-derives and pins strata''s…'
type: chore
created: '2026-12-15T15:04:57Z'
author: sofa
source: null
external_ref: sofa:review-finding:2c838277c3d27ac07353c69a6a0c4ded49fd847717327e81ccaa0fc060ddb8c9
links:
- type: discovered-from
  target: sofa-ddfd100c0490c8539c8c82f6c9033616
attachments: []
---

Independently found by the review of sofa-ddfd100c0490c8539c8c82f6c9033616 (pull request #222) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/gateway/strata.yaml strata block rates/cap vs tests/sofa/test_gateway_price_headroom.py CatalogBoundaryGuardTest.test_untouched_blocks_stay_pinned
scenario: A later edit silently changes strata's declared rates or cap in the installed catalog; ledger reserve/settle and the headroom comment then reference numbers no test pins
expected: A silent edit to strata's declared rates or cap fails a guard (pins re-derived by whichever operator-confirmed change edits them, per the C3 rule that no pin asserts a value its change did not re-derive)
observed: CatalogBoundaryGuardTest pins strata's model string, max_parallel_requests and comment wording but not its input_cost_per_token 2.4e-8, output_cost_per_token 1.44e-7 or cap 0.03/0.18 - confirmed by the supplied C3 guard proof where a strata input mutation left the case green; the comment's cited numbers (0.024/0.144 vs 0.03/0.18) are likewise unasserted
evidence: guard_proofs C3 entry ('the case does not pin [strata input], so it stayed green'); CatalogBoundaryGuardTest additions at head pin deepseek numbers and comment wording only; new StrataCommentRuleTest asserts the word 'headroom' and the absence of an equality claim, not any number
suggested fix: File as its own item: an operator-confirmed change re-derives and pins strata's input/output rate and cap in CatalogBoundaryGuardTest (values plus the rate-below-cap headroom relationship numerically), so silent edits to the untouched strata block go red instead of only staling the comment. This change cannot add those pins itself without violating the no-unre-derived-pins criterion.
