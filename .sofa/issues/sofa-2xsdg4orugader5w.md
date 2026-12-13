---
schema: 1
id: sofa-2xsdg4orugader5w
title: 'File a work item: either add a dedicated outbound-request sensor for…'
type: chore
created: '2026-12-13T12:39:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:35a1a9d105dcb7e3fc9cfff5e6e44be8ad413e1f7bbb8bd830528b5774065cd4
links:
- type: discovered-from
  target: sofa-883ddc50461b6f10462ba4378c77c05d
- type: blocks
  target: sofa-iamzo3hlpoh7b4vw
attachments: []
---

Independently found by the review of sofa-883ddc50461b6f10462ba4378c77c05d (pull request #101) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_dashboard.py: deleted _NETWORK regex (base :19) and test_dashboard_module_has_no_network_code (base :203-207); current network sensors are test_dashboard_module_serves_loopback_only, test_http_routes, and tests/sofa/test_dashboard_sensor_retarget_guard.py
scenario: A future edit to src/sofa/dashboard.py adds an outbound call (urllib.request.urlopen, requests., http.client) alongside the loopback server; a reviewer asks which test detects it.
expected: If the dashboard's network contract still includes a no-outbound-requests (no-exfiltration) guarantee, that guarantee is backed by a test that can actually pass.
observed: After the retarget the only network sensors are the loopback bind-literal count, the no-"0.0.0.0" literal check, the make_server host/addr signature pin, and the runtime server_address loopback assert; no case detects outbound-request calls. The deleted no-network claim nominally covered urlopen/requests but was already false against the serving module, so on main it provided no effective coverage either.
evidence: Supplied diff deletes _NETWORK (socket|http\.server|bind\(|urlopen|requests\.) and its case; new cases carry no urlopen/requests needle; C5 notes record the stale claim red at earlier baseline 1cbdbd38 (567/1); design-guard needles include "no secrets" but no outbound sensor.
suggested fix: File a work item: either add a dedicated outbound-request sensor for src/sofa/dashboard.py as its own true claim, or record the design decision that loopback-only serving is the entire network contract.
