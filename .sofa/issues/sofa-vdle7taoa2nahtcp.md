---
schema: 1
id: sofa-vdle7taoa2nahtcp
title: 'Add one diwan-level case mirroring the input case: begin_request with booked…'
type: chore
created: '2026-12-16T12:49:23Z'
author: sofa
source: null
external_ref: sofa:review-finding:bc2e4b9531b326858b11d593313032df6f98b5e95de3bbc0e2551542873c2ed8
links:
- type: discovered-from
  target: sofa-d7da11af0d08728e92eec9730463221d
attachments: []
---

Independently found by the review of sofa-d7da11af0d08728e92eec9730463221d (pull request #271) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/diwan/__init__.py:523 (output operand); tests/diwan/test_ledger_max_input_units.py
scenario: A future edit drops or inverts only the output operand of the settle mismatch check (the same condition whose input operand this change's guard c5 now pins); no diwan-level case fails because no case settles usage with output above the booked maximum.
expected: Both operands of the settle usage-quarantine mismatch check at src/diwan/__init__.py:523 (input_tokens > q["max_input"] or output_tokens > q["max_output"]) should each be pinned by a mutation-failing unit guard at the diwan level, as the input side now is.
observed: The new module settles only with input 1001 above the booked 1000 while output stays at 0; no case settles with output above the booked maximum, so the output operand's liveness rests on unexamined sofa-level coverage.
evidence: tests/diwan/test_ledger_max_input_units.py pins the input operand only (settle 1001 vs booked 1000 -> Refused; guard proof c5 removes the input operand and the case fails). No other tests.diwan module exists in the head inventory. The existing sofa-level case tests.sofa.test_gateway_context.GatewayContextContractTests.test_provider_usage_above_the_booked_maximum_is_refused_not_resettled plausibly covers the output side; its body was not supplied, so that mitigation is hypothesis, not confirmed check. The control itself is intact in source (diwan:523 preimage quoted in the c5 guard proof).
suggested fix: Add one diwan-level case mirroring the input case: begin_request with booked output 256, settle with output 257 (input within booked max) -> Refused 'unexpected identity or usage'; it becomes guard-provable by mutating the output operand to a tautology. Optionally assert the request stays unsettled after the refused settle.
