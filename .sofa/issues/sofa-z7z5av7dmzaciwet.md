---
schema: 1
id: sofa-z7z5av7dmzaciwet
title: Encapsulate bridge turn state and lifecycle instead of a shared mutable dict
type: chore
created: '2026-12-22T23:25:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:68bff4f79ed66c4c4f4d06734ecd13ff
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:bridge
Observed: Mutable state has three writers and no invariant; lifecycle and cleanup are implicit in closures.
Expected: A BridgeTurn object with explicit states (open/used/charged/failed) and methods; heartbeat/server cleanup guaranteed in one contextmanager path.
Evidence: bridge initialises state with used/charged/error; do_POST sets state['used'] = True and state['error'] = exc; _completion writes state['charged'] = True; bridge's finally reads state['error'] and re-raises. Handler exposes self.response_started without declaration. The contextmanager defines a nested Handler, heartbeat thread closure, Server subclass, server lifecycle, and exception propagation.
Suggested change: Replace the dict with a BridgeTurn state object; move do_POST request handling and heartbeat lifecycle into methods with try/finally cleanup.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add tests/sofa/test_gateway_bridge_state.py covering second-request refusal, single error propagation, and heartbeat thread join after success/failure; run python -m unittest tests.sofa.test_gateway_bridge_state.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

bridge uses state = {'used': False, 'charged': False, 'error': None} shared across bridge(), Handler.do_POST, and _completion; Handler also sets self.response_started. The same dict carries single-use, charging, and error state, so no writer is constrained and the finally block re-raises whatever the last writer set. Heartbeat-thread and server lifecycle are nested in the same contextmanager.
Finding key: bridge-state-lifecycle
