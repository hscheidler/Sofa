---
schema: 1
id: sofa-hlieuqcvjqmzky5r
title: 'File as its own item, not part of this pull request: first read…'
type: chore
created: '2026-12-13T21:43:07Z'
author: sofa
source: null
external_ref: sofa:review-finding:b9dba78f996547cf5919ff898f072e781541552f8d2365bb79a5b730360ae2fb
links:
- type: discovered-from
  target: sofa-1e28bbc50c8e9f22860f8d286c4324a8
attachments: []
---

Independently found by the review of sofa-1e28bbc50c8e9f22860f8d286c4324a8 (pull request #108) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_service_health.py C1-C6 acceptance set; src/sofa/gateway.py:88-101 transport conversion (not supplied)
scenario: service_health probes a gateway that answers slower than the timeout, so the opener raises TimeoutError/socket.timeout; the pinned guarantee is that the probe returns ok False with nonempty error and remedy and never raises.
expected: A transport timeout is classified like the other transport faults (URLError, HTTPError, body refusals): the probe returns a structured ok False result, and a test pins that result.
observed: No supplied criterion or guard proof drives a timeout through the probe: C3 pins URLError(ConnectionRefusedError), C4 pins HTTPError 500, C5 pins empty and non-JSON bodies; the new tests in this diff cover HTTPError re-raise and call shape only. src/sofa/project_config.py, src/sofa/gateway.py and tests/sofa/test_service_health.py were not supplied, so the except breadth at gateway.py:88-101 and the subject of the extra case c9 (cited in design_promises among the fault paths) are unverified - the gap is likely but not confirmed.
evidence: Criteria C1-C6 and the six guard proofs enumerate refused, HTTP-status and body faults only; GatewayLocalJsonTransportTests covers HTTPError alone; design_promises groups c9 with 'all fault paths assert returned result' without naming its fault; the supplied test inventory predates collection (loader failures) and cannot confirm or refute a timeout case at head.
suggested fix: File as its own item, not part of this pull request: first read gateway.py:88-101 and the unsupplied c9 case in tests/sofa/test_service_health.py to confirm the timeout path is unconverted and uncovered; then add one service_health case whose fake opener raises TimeoutError('timed out') and assert ok False with the timeout text in error, a nonempty remedy, and no raise (mirror of C3).
