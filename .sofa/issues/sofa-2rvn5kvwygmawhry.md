---
schema: 1
id: sofa-2rvn5kvwygmawhry
title: provider_budget.remaining conflates malformed 200 payloads with an unmetered
  key
type: chore
created: '2026-12-22T23:47:40Z'
author: sofa
source: null
external_ref: sofa:quality-review:831da52892bf80b28b25813083ba6697
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/provider_budget.py:remaining
Observed: `json.loads(b'[]')` raises AttributeError (list has no .get) which escapes the except clause, and `{"data": {"budgets": [{}]}}` returns remaining_usd=None, indistinguishable from a legitimately unmetered key.
Expected: Every unexpected payload shape is either a named Refused with context or an explicit 'budget unknown' value, never silently mapped to unmetered; a non-object JSON body is converted to Refused.
Evidence: `data = json.loads(response.read().decode("utf-8")).get("data") or {}` inside `except (OSError, ValueError)`; then `remaining_usd = budget.get("remaining_usd", data.get("limit_remaining"))` with no shape check, while the docstring states `remaining_usd` and `limit_usd` are None when the key sets no credit limit (unmetered).
Suggested change: Validate that the decoded payload is a dict with a dict `data`; require at least one recognised budget field before treating None as unmetered; raise Refused naming the unexpected payload when shape checks fail, and widen the except clause (or raise a specific error) so non-object JSON cannot escape as AttributeError.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add tests/sofa/test_provider_budget.py stubbing urlopen to return b'[]', b'{"data": null}', and b'{"data": {"budgets": [{}]}}' and assert Refused or explicit unknown state; run `python -m unittest tests.sofa.test_provider_budget`. Today the first raises AttributeError and the third returns remaining_usd=None.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

remaining() wraps only OSError/ValueError around the HTTP read. A successful 200 whose JSON is not an object raises an uncaught AttributeError from `json.loads(...).get('data')`, and a JSON object with missing or renamed budget fields falls through the `.get` chains to `remaining_usd: None`, which the docstring defines as 'the key sets no credit limit (unmetered)'. Both turn an upstream contract failure into either a bare non-Refused exception or a silent 'unlimited credit' reading, so budget enforcement can be skipped exactly when the OpenRouter payload shape drifts.
Finding key: provider-budget-unmetered-conflation
