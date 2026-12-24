---
schema: 1
id: sofa-ootxffpj3ymukbzl
title: Do not let CredentialsExpired take the fallback-permitting NotDispatched path
type: chore
created: '2026-12-22T23:59:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:630b370de2320ac8ad87dba3e5d200e6
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component gateway · component level
Location: src/sofa/gateway.py:CredentialsExpired / _completion
Observed: Credential-expiry exception inherits fallback permission and has no distinct handling.
Expected: CredentialsExpired is a terminal, non-fallback refusal that surfaces operator repair and does not trigger another inference or fallback route.
Evidence: class CredentialsExpired(NotDispatched) is defined with the docstring 'The deployment refused authentication before inference. Operator repair required.' The recorded _completion handling catches NotDispatched, calls ledger.not_sent(request), and only special-cases isinstance(exc, BudgetExceeded) to call ledger.pause(...). Therefore CredentialsExpired follows the same fallback-permitting path.
Suggested change: Stop subclassing the fallback-permitting NotDispatched for CredentialsExpired, or add an explicit CredentialsExpired branch in _completion that refuses without fallback and records the operator-repair condition.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a tests/sofa/test_gateway_context.py case where GatewayStub.infer raises CredentialsExpired on the first call; assert the exception reaches the caller, gateway.calls has length one, no fallback/retry occurs, and the ledger records the appropriate refusal or pause. Run python -m unittest tests.sofa.test_gateway_context.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

CredentialsExpired subclasses NotDispatched, whose docstring says only it permits fallback. In _completion's except NotDispatched block only BudgetExceeded is singled out; a CredentialsExpired is handled as fallback-permitting with no distinct operator-repair path. Authentication expiry must fail closed instead of silently continuing or falling back. Separate the exception or handle CredentialsExpired explicitly and test that no further provider attempt occurs.
Finding key: gateway-credentials-expired-fallback
