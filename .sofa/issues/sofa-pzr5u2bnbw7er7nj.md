---
schema: 1
id: sofa-pzr5u2bnbw7er7nj
title: Probe failure-path test depends on the host leaving loopback port 9 closed
type: chore
created: '2026-12-22T23:51:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:f8c62670f980db0f7b681c62b9e92691
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: tests/sofa/test_gateway_admin.py:ProbeTests.test_probe_returns_none_when_nothing_answers
Observed: Test result measures the host network stack; on a host with a listener on port 9 (or different refusal behaviour) it fails for reasons unrelated to probe's error path, and it always burns the probe timeout budget.
Expected: The unreachable-endpoint path is exercised deterministically by stubbing the opener/socket or by binding a local refusing endpoint owned by the test.
Evidence: `self.assertIsNone(gw.probe("http://127.0.0.1:9/v1", timeout=1))` — a real URL and real timeout with no stub or local refused socket.
Suggested change: Patch gateway_admin's HTTP opener (or an injected probe transport) to raise URLError/return non-200 and assert probe returns None, removing the real 127.0.0.1:9 network dependency and the timeout budget.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Bind a listener on 127.0.0.1:9 (or run in a container that binds it) and rerun `python -m unittest tests.sofa.test_gateway_admin`; current test fails while a stubbed test passes deterministically.
Affected paths: tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test that is supposed to exercise probe's 'nothing answers' recovery path calls the real probe against http://127.0.0.1:9/v1 with timeout=1. The outcome depends on whether anything listens on port 9 and on host connection-refusal timing rather than on probe's failure handling, so the error path is only exercised when the environment happens to leave the port closed (and costs a fixed 1s ceiling on hosts that do not refuse immediately).
Finding key: probe-flaky-loopback-test
