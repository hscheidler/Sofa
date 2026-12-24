---
schema: 1
id: sofa-iockeiwhhaw2vn4n
title: Bridge propagates request failure through a shared string-keyed dict and a
  400 fallback that hides partial charges
type: chore
created: '2026-12-22T23:49:57Z'
author: sofa
source: null
external_ref: sofa:quality-review:a6ad82599cab9dca270bd7847c85b7a6
links:
- type: duplicates
  target: sofa-z7z5av7dmzaciwet
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/gateway.py:bridge
Observed: The propagated failure carries no indication of partial work: whether a request was booked/charged cannot be read from the exception or from the 400 fallback, and two writers mutate the same dict without an invariant.
Expected: A single per-request outcome object owned by the bridge records phase (used/charged/settled/error) and failure propagates with enough context for the caller to know whether work was charged; the 400 fallback is only emitted after reconciling that outcome.
Evidence: Recorded gateway structure: `state = {'used': False, 'charged': False, 'error': None}`; Handler.do_POST sets `state['used'] = True` and `state['error'] = exc`; `_completion` writes `state['charged'] = True`; bridge's finally reads state['error'] and re-raises it; Handler additionally exposes an undeclared self.response_started. (bridge/_completion bodies were truncated in the supplied excerpt; evidence is the recorded gateway observation.)
Suggested change: Replace the state dict with a small RequestState class (attributes used, charged, error, response_started) passed explicitly; in do_POST, reconcile charged/settled before selecting the error response; make bridge's finally re-raise a structured exception that includes the charge state.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Test _completion raising after ledger.begin_request/settlement and assert the bridge's propagated error or HTTP body states that the request was booked/charged; run the bridge tests under tests.sofa.test_gateway_context or a new tests/sofa/test_gateway_bridge.py.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Per-request lifecycle state is a bare dict shared across bridge(), Handler.do_POST and _completion, and the failure channel is state['error']. do_POST captures an exception into state['error'] and answers with a 400 fallback, while _completion may set state['charged'] = True; the bridge context manager then re-raises state['error'] after the server thread joins without cross-checking the charged/booking flags. A failure after a booking or charge is therefore reported the same as one before it, and a client-visible 400 can hide that the ledger already holds or settled a request. Nothing constrains which scope writes which key.
Finding key: bridge-state-dict-error-propagation
