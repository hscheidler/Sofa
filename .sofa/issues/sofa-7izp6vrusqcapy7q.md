---
schema: 1
id: sofa-7izp6vrusqcapy7q
title: 'Process review: repeated referee loop for sofa-aee3723ea94843cc474d6ffe8a715c61'
type: task
created: '2026-12-28T19:28:59Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-aee3723ea94843cc474d6ffe8a715c61 — Tag each human gate with why it was opened and the code it cites
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 3 reached: check-build failed: unit-tests: error: test_gate_records_cause_newcomers_and_legacy_default (tests.sofa.test_promote.gatecausetests.test_gate_records_cause_newcomers_and_legacy_default) | attributeerror: 'promoter' object has no attribute 'actor' | fail: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_suite_sensor.fullsuitesensor.test_the_full_unfiltered_suite_command_stays_green)
Last failure: Correction limit 3 reached: check-build failed: unit-tests: ERROR: test_gate_records_cause_newcomers_and_legacy_default (tests.sofa.test_promote.GateCauseTests.test_gate_records_cause_newcomers_and_legacy_default) | AttributeError: 'Promoter' object has no attribute 'actor' | FAIL: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_suite_sensor.FullSuiteSensor.test_the_full_unfiltered_suite_command_stays_green)

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
