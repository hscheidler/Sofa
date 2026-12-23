---
schema: 1
id: sofa-7a9bd398d15b8b2358edd7e1b1bea7ed
title: Replace alias-blind no-network grep with an AST network check
type: task
created: '2026-12-13T08:15:40Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7a9bd398d15b8b2358edd7e1b1bea7ed
links:
- type: discovered-from
  target: sofa-wvejdyd2uev5jfye
- type: grouped-into
  target: sofa-403feeab436146e51b7c75c47e0b1919
attachments: []
---

tests/sofa/test_dashboard.py:19 `_NETWORK` greps literal tokens only.
Misses aliases: `from http import server as http_server` (reproduction gap 1).
Sensor at tests/sofa/test_dashboard.py:203-207 passes against a module that serves HTTP by design.
Retarget: AST scan for socket/http/urllib imports and bind/urlopen/requests use.
Keep loopback-only contract: bind ('127.0.0.1', 0), no host option.
Reconcile with tests/sofa/test_dashboard_design_guard.py:18 literal '127.0.0.1' pin.
Retire or rewrite the stale 'module has no network code' case.
Do not edit protected design guards.
