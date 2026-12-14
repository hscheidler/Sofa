---
schema: 1
id: sofa-wvejdyd2uev5jfye
title: 'Retarget or retire the sensor: assert the new contract instead (binds…'
type: chore
created: '2026-12-13T03:31:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:356a631518c02bda73e0ba64417288dfdced6a2684b7c2711e51340ff219b666
links:
- type: discovered-from
  target: sofa-6666c39d1a55675e743d363efd4e5fec
- type: blocks
  target: sofa-qpvln67pogwp4pwv
- type: blocks
  target: sofa-orbrjxvw5wmqleaq
attachments: []
---

Independently found by the review of sofa-6666c39d1a55675e743d363efd4e5fec (pull request #76) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_dashboard.py, BacklogTests.test_dashboard_module_has_no_network_code (pre-existing case, untouched by this diff)
scenario: Any suite run after this change: the sensor named 'module has no network code' runs against a module that now binds and serves HTTP on purpose.
expected: A suite test's claim matches the module's documented contract; the sensor set tells one consistent story (either 'no network' or 'loopback-only by design, no host option').
observed: The greps (socket|http.server|bind(|urlopen|requests.) match nothing in the new source ('from http import server as http_server'; HTTPServer binds internally), so the case passes while contradicting the module's actual, by-design behavior. The module docstring was updated by this change to document the HTTP routes; the test text was deliberately left untouched. The false 'no network' claim can mislead later guards and readers.
evidence: Diff shows zero edits to that case; head source contains no literal 'http.server'/'bind('/'socket'/'urlopen'/'requests.' tokens; the implementer's observation flags the same mismatch. Established by reading the source against the grep terms, not by running the grep.
suggested fix: Retarget or retire the sensor: assert the new contract instead (binds ("127.0.0.1", 0) with no host option - reuse the existing literal pin plus an absence-of-host-parameter check), or replace the no-network greps with a loopback-only bind check; reconcile with tests/sofa/test_dashboard_cli_guard_pins and the design needle guards so the sensor set stays consistent.
