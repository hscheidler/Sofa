---
schema: 1
id: sofa-g65a22evlfmvtfcm
title: Separate credentials expiry from the fallback-permitting NotDispatched error
type: chore
created: '2026-12-22T23:32:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:da30071a05311d84a33ca6b46ed8e9c2
links:
- type: duplicates
  target: sofa-ootxffpj3ymukbzl
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component gateway · component level
Location: src/sofa/gateway.py:NotDispatched / CredentialsExpired
Observed: The exception hierarchy conflates 'safe to retry/fallback' with 'must stop for operator repair' and forces callers to use isinstance side checks.
Expected: CredentialsExpired should not be a NotDispatched subtype, or NotDispatched should expose an explicit fallbackability policy so fatal auth is handled separately.
Evidence: src/sofa/gateway.py defines CredentialsExpired(NotDispatched) and NotDispatched's docstring says only it permits fallback; _completion's except NotDispatched block special-cases only BudgetExceeded before calling ledger.not_sent.
Suggested change: Make CredentialsExpired a sibling fatal error (or add an explicit retryable/fallback flag) and handle it distinctly from NotDispatched in _completion and higher-level callers.
Impact: high · Effort: s · Confidence: medium
Check/sensor: Add a test that makes the stub infer raise CredentialsExpired and asserts the completion/fallback path does not treat it as a retryable NotDispatched; also guard issubclass(CredentialsExpired, NotDispatched).
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

CredentialsExpired subclasses NotDispatched, whose documented contract says only that error permits fallback, but credentials expiry is an operator-repair condition. The catch site only distinguishes BudgetExceeded, so an expired credential can be handled as a generic no-inference fallback.
Finding key: credentials-fallback-taxonomy
