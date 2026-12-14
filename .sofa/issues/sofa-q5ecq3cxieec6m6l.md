---
schema: 1
id: sofa-q5ecq3cxieec6m6l
title: 'File its own item: read the 200-path of service_health in…'
type: chore
created: '2026-12-13T21:43:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:c15c2a57b025ac804a74d39cb8030d10a8404a745b177b50eec4614cdb9dc3ce
links:
- type: discovered-from
  target: sofa-1e28bbc50c8e9f22860f8d286c4324a8
attachments: []
---

Independently found by the review of sofa-1e28bbc50c8e9f22860f8d286c4324a8 (pull request #108) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py service_health 200-path (implementation present at base 7997834, not in this diff); pinned set is tests/sofa/test_service_health.py C1-C6
scenario: A gateway answers HTTP 200 with valid JSON that is not the documented payload shape (an object without 'data', or a non-object body) and an operator or script runs the health probe.
expected: Per the design promise 'probe never raises': the probe returns a result (ok False with nonempty error and remedy, or a documented verdict) — no exception escapes the probe for any 200 body.
observed: No supplied case pins this input: C1 pins only {"data":[{"id":"m"}]}; C2-C5 cover refusal, URLError, HTTPError, empty and non-JSON bodies. Behavior for 200 + wrong-shape JSON is unevidenced; the verification report cites a seventh case c9 not among the supplied criteria, so the corner may already be pinned.
evidence: Criteria C1-C6 and the six guard proofs enumerate exactly the pinned fault inputs; suite green 627/627 shows no failure, not that the path is pinned; sources not supplied, so the code check is unrun. evidence-strength: hypothesis; source-trust: reported-only.
suggested fix: File its own item: read the 200-path of service_health in src/sofa/project_config.py; if a parsed body without a usable payload can escape as an exception, classify it to ok False with nonempty error/remedy and pin it with a case (or point to c9 if it already covers this corner); otherwise record the existing pinning case and close the item.
