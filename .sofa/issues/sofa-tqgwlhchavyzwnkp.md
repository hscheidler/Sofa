---
schema: 1
id: sofa-tqgwlhchavyzwnkp
title: 'File a separate follow-up item: extend the headroom guard with a pinned…'
type: chore
created: '2026-12-14T04:25:40Z'
author: sofa
source: null
external_ref: sofa:review-finding:81b9dac94e02b9cfcb340b406671c7aa44bad9fe691c5de7a5beefbc1ae38d54
links:
- type: discovered-from
  target: sofa-157e9fd2824f26611808bdcdd55124c4
attachments: []
---

Independently found by the review of sofa-157e9fd2824f26611808bdcdd55124c4 (pull request #122) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_gateway_price_headroom.py (VerifierRoutePriceHeadroomTest.test_glm_route_cap_is_strictly_above_list_price); config/gateway/strata.yaml:47-53
scenario: A future catalog edit lowers the declared rates below the model's real list price while keeping the cap strictly above the rate (e.g. rate 5.0e-8 with cap 0.09): the ledger reserve, computed from the declared rate, then under-covers the settled cost.
expected: The guarantee the glm comment states ('a reservation never under-covers the settled cost') should be enforced by a guard check that the declared rates stay at or above the documented list-price floor ($0.074/$0.24 per million), not only that cap > rate.
observed: The new guard asserts only Decimal cap > rate*1e6 on both sides; the rate-vs-list half of the guarantee has no check (the list price is external to the config, so nothing in the tree pins it). Head values satisfy the guarantee (0.08/0.26 ≥ 0.074/0.24), so nothing is broken today.
evidence: Guard source in the diff computes prompt_cap/completion_cap vs rate*1e6 only, with no list-price constant; criterion C2 and the decided design point ('cap>rate wins ... reservation then covers list price, not the cap ceiling') scope the guard to cap>rate; the under-enforcement predates this change — base had no price guard at all, and the change did not cause or expose it.
suggested fix: File a separate follow-up item: extend the headroom guard with a pinned list-price floor asserting input_cost_per_token*1e6 >= 0.074 and output_cost_per_token*1e6 >= 0.24, and rename the case (or add a second case) so the name 'strictly_above_list_price' matches what is actually asserted.
