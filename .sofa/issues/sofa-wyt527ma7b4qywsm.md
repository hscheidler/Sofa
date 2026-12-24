---
schema: 1
id: sofa-wyt527ma7b4qywsm
title: Extract the literal 'unreconciled provider request' pause token into a named
  constant
type: chore
created: '2026-12-24T06:19:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:71b392dd3ef3a5a228761bd10dd3a977
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.cancel; Ledger.clear_unreconciled_pause; Ledger.clear_reconciled_pause; Ledger.retire_local_attempt
Observed: Magic string used as a control-flow and persistence token in multiple methods.
Expected: A single module constant (e.g. UNRECONCILED_PAUSE) referenced everywhere the token is written or compared.
Evidence: The literal appears in writes and comparisons across four methods (`paused='unreconciled provider request'` in SQL and equality guards).
Suggested change: Define `UNRECONCILED_PAUSE = 'unreconciled provider request'` and replace all literals and SQL strings with it.
Impact: low · Effort: s · Confidence: high
Check/sensor: grep -n "unreconciled provider request" src/diwan/__init__.py (expect the constant definition only) plus tests/sofa/test_ledger_wedge_sweep.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The pause-state token `'unreconciled provider request'` is written and compared as a bare string literal in `pause`/`clear_unreconciled_pause`/`clear_reconciled_pause`/`retire_local_attempt` (and is the string operators see in the ledger). A typo in one comparison silently disables a pause-clearing guard, and the token's spelling is part of the operator-visible contract.
Finding key: ledger-pause-token-literal
