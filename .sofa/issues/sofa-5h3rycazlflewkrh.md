---
schema: 1
id: sofa-5h3rycazlflewkrh
title: Synchronize heartbeat and request-thread SSE writes in gateway bridge
type: chore
created: '2026-12-23T00:02:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:730e27911f8851579f9ef75548e371c7
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component gateway · class level
Location: src/sofa/gateway.py:bridge.Handler.do_POST
Observed: Two threads can touch the same response writer/state (`wfile`, `response_started`, state dict) without locking; heartbeat thread lifetime is controlled only by contextmanager cleanup after the handler path.
Expected: Response writes are single-owner or guarded by a lock/event; heartbeat is stopped and joined before final envelope writes; per-request lifecycle state is encapsulated and synchronized.
Evidence: Smell observations record a background heartbeat thread plus streaming setup in do_POST, `self.response_started` as informal per-request state, and `state = {'used': False, 'charged': False, 'error': None}` written by do_POST/_completion and read by bridge's finally after the server thread joins. No lock or synchronization appears in the supplied bridge/Handler code.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a bridge test with a fake wfile and shortened heartbeat interval asserting every emitted SSE frame is well-formed and no write occurs after completion; run `python -m unittest tests.sofa.test_gateway_optimizer tests.sofa.test_gateway_context`.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The bridge's heartbeat closure and Handler.do_POST share response state (`self.response_started`) and the socket writer without a lock or ownership handoff. Interleaved heartbeats or trailing writes can corrupt the SSE/JSON envelope or write after the response is closed; the shared state dict also carries lifecycle and error flags across the server thread and context manager. Give one component ownership of response writes and stop/join the heartbeat before final framing.
Finding key: gateway-bridge-heartbeat-race
