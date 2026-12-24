---
schema: 1
id: sofa-xceedq2t24q3s55l
title: CredentialsExpired inherits the fallback-permitting NotDispatched contract
  although it requires operator repair
type: chore
created: '2026-12-22T23:48:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:f392fe8521e4f35c1906d06a6ae1cd7a
links:
- type: duplicates
  target: sofa-ootxffpj3ymukbzl
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/gateway.py:CredentialsExpired
Observed: A CredentialsExpired is treated identically to a generic NotDispatched for pause/deferral purposes; nothing in the propagated outcome records that operator repair is required.
Expected: CredentialsExpired has a distinct classification (sibling of NotDispatched or explicit branch) that still guarantees no inference happened, but pauses/surfaces the operator-repair condition rather than silently permitting fallback like a benign non-dispatch.
Evidence: `class NotDispatched(RuntimeError): """A trusted adapter proved no inference took place. Only this permits fallback."""` and `class CredentialsExpired(NotDispatched): """The deployment refused authentication before inference. Operator repair required."""`; recorded handling: in _completion's `except NotDispatched` block `ledger.not_sent(request)` runs and only `if isinstance(exc, BudgetExceeded): ledger.pause(...)`.
Suggested change: Separate the 'permits fallback' predicate from the exception class hierarchy: keep NotDispatched for proven non-dispatch, give CredentialsExpired its own handling in _completion that records not_sent and pauses (or emits an operator-repair outcome), and document which callers may fall back.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Unit test where the injected gateway raises CredentialsExpired and asserts the ledger records a pause/operator-repair deferral, while a plain NotDispatched still marks not_sent and permits fallback; run `python -m unittest tests.sofa.test_gateway_context`.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

NotDispatched is documented as the only exception that permits fallback, and CredentialsExpired subclasses it while its own docstring says operator repair is required. The recorded handling in _completion's `except NotDispatched` marks the request not sent and only singles out BudgetExceeded for ledger.pause, so an auth-expired deployment takes the plain fallback path with no distinct operator-repair signal or pause. Callers that decide retry/fallback/pause by isinstance check cannot separate benign non-dispatch from a refused-authentication condition.
Finding key: credentials-expired-fallback-contract
