---
schema: 1
id: sofa-lptk24a2dn47zlsu
title: Make CredentialsExpired and BudgetExceeded explicit refusal policies instead
  of fallback-permitting NotDispatched subclasses
type: chore
created: '2026-12-22T23:18:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:7f83fbb58f929613422cccd8e27636b3
links:
- type: duplicates
  target: sofa-ootxffpj3ymukbzl
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:NotDispatched/CredentialsExpired/_completion
Observed: A CredentialsExpired exception is a NotDispatched and therefore takes the fallback-permitting path with no operator-repair-specific handling.
Expected: Refusal categories that explicitly distinguish retryable non-dispatch, operator repair, and ledger pause; call sites handle each policy rather than relying on one fallback-permitting base class.
Evidence: NotDispatched docstring: 'Only this permits fallback.' CredentialsExpired subclasses NotDispatched but its docstring says 'Operator repair required.' BudgetExceeded subclasses NotDispatched to pause the ledger. In _completion's except NotDispatched block, only BudgetExceeded is singled out: ledger.not_sent(request); if isinstance(exc, BudgetExceeded): ledger.pause(...).
Suggested change: Give each refusal type an explicit fallback/repair policy, or make CredentialsExpired and BudgetExceeded siblings of NotDispatched rather than subclasses; handle each class explicitly in _completion.
Impact: high · Effort: m · Confidence: medium
Check/sensor: New unit test where gateway.infer raises CredentialsExpired and _completion asserts no fallback and correct operator-repair reporting; python -m unittest discover -s tests/sofa -p 'test_gateway_context.py' must stay green.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The refusal hierarchy conflates transient non-dispatch with operator repair and ledger pause. NotDispatched is documented as the only type that permits fallback, yet CredentialsExpired subclasses it while requiring operator repair, and the completion loop only single-cases BudgetExceeded. This allows a credentials-expiry condition to follow the generic fallback path without distinct handling.
Finding key: gateway-credential-refusal-policy
