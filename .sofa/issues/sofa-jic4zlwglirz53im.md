---
schema: 1
id: sofa-jic4zlwglirz53im
title: 'Bridge and _completion entry contracts are undocumented: 15/16 parameters,
  shared state keys, ledger side effects, error taxonomy, positional return tuple'
type: chore
created: '2026-12-22T23:36:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:489b180f27c57d3838cdf35486b8d6fe
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component gateway · component level
Location: src/sofa/gateway.py:bridge, _completion
Observed: No documented contract for the bridge's public entry: parameter meanings (cap, final_reserve, source, tracker, memory, schema, validate, read_issue), required side effects on the ledger and state dict, the return tuple order, or which exception a caller may treat as fallback-permitting.
Expected: Docstrings (or a named result/state type with documented keys) stating each parameter's meaning, the ledger and state side effects performed, the exception taxonomy with the caller action each permits, and the return tuple order; the exception classes documented at one definition site.
Evidence: bridge(ledger, run, route, model, gateway, cap, *, record, source, deadline, final_reserve, tracker, memory, schema, validate, read_issue) takes 15 parameters and _completion(ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue) takes 16, neither with a docstring; gateway.py initialises state = {'used': False, 'charged': False, 'error': None}, Handler.do_POST sets state['used']/state['error'] and _completion sets state['charged']; _completion returns request, tin, tout, choice['message'] positionally (consumed as result[3]['content'] in tests/sofa/test_gateway_context.py); NotDispatched and CredentialsExpired carry one-line docstrings ('Only this permits fallback' / 'Operator repair required') while BudgetExceeded is defined mid-module with none and is the only one singled out in `except NotDispatched`.
Suggested change: Add docstrings to bridge() and _completion() covering parameters, the state keys they read/write ('used', 'charged', 'error'), ledger.begin_request/settle/not_sent/pause calls, tracker/memory/schema/validate/read_issue roles, the return tuple order, and the NotDispatched/CredentialsExpired/BudgetExceeded caller contract; move BudgetExceeded next to the other two so the taxonomy has one documented definition site.
Impact: high · Effort: m · Confidence: high
Check/sensor: `python -c 'import sofa.gateway as g; print(g.bridge.__doc__, g._completion.__doc__)'`; `python -m unittest tests.sofa.test_gateway_context` for behaviour that the docstring must describe.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The two functions that external callers and tests actually use have no docstrings describing purpose, inputs, side effects, errors or return shape, and the only prose about the failure taxonomy is two one-line class docstrings. A caller cannot learn from the code that a call books and settles ledger requests, mutates state['charged'], emits tracker events, or which exception permits fallback. This is missing information on the component's most important interface.
Finding key: gateway-entry-contract-undocumented
