---
schema: 1
id: sofa-z5gkk7nlcuhfdkmq
title: Research loop re-queries the ledger and re-decodes the run row on every round
type: chore
created: '2026-12-22T23:54:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:807c1b47ab153c8c7999df33df1e6188
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component gateway · function level
Location: src/sofa/gateway.py:_completion
Observed: Each research round issues a fresh run-row read, a pin JSON decode and a full usage read to derive a single count that only changes when this loop books a request.
Expected: The run row and pin are read once per _completion invocation and the remaining-rounds count is decremented locally (or obtained as a single scalar count from the ledger), so each round costs one begin_request and one settle and no re-reads.
Evidence: Smell observation: `_completion performs reservation arithmetic over data the ledger owns ...: it fetches the run row (row = ledger.get(run)), decodes the pin itself (pin = json.loads(row['pin'])), and computes research_left = row['iterations'] - len(ledger.usage(run)) - 1 before booking with ledger.begin_request and settling with ledger.settle(...)`; tests/sofa/test_gateway_context.py LedgerStub implements get()/usage()/begin_request()/settle() and records each call.
Suggested change: Hoist ledger.get(run) and the pin decode above the loop, track rounds used locally (or add a ledger.remaining_iterations(run) scalar accessor), and stop calling ledger.usage(run) inside the loop body.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Extend the LedgerStub in tests/sofa/test_gateway_context.py to count get()/usage() calls and assert they are 1 and 0-or-1 respectively for a 2-round scripted run; `python -m unittest tests.sofa.test_gateway_context -v` must stay green.
Affected paths: src/sofa/gateway.py, src/diwan/__init__.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_completion reads the run row and the full usage list inside the outer while True to compute the remaining research rounds: `row = ledger.get(run)`, `pin = json.loads(row['pin'])`, and `research_left = row['iterations'] - len(ledger.usage(run)) - 1`. The loop is the per-round iteration over research turns, so the same invariant row and the growing usage list are fetched and decoded again for each round on top of the begin_request/settle traffic. If ledger.usage returns a list of rows (it is used via len()), the per-round cost also grows with the number of prior rounds, making the loop quadratic in ledger reads. The ledger already owns iterations/usage, so this is accounting performed outside the object that holds the data.
Finding key: gateway-ledger-usage-per-round
