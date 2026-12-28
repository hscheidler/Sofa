---
schema: 1
id: sofa-ar5tgyxilu7oq3bv
title: 'Process review: repeated referee loop for sofa-e5bbed172728136af27c3d7e7e00b26c'
type: task
created: '2026-12-28T07:32:43Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-e5bbed172728136af27c3d7e7e00b26c — Answer ref-existence gate questions with the checker, not a human
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 3 reached: check-build failed: unit-tests: fail: test_gate_names_item_and_checkout_revisions (tests.sofa.test_classification_gate_provenance.classificationgateprovenancetests.test_gate_names_item_and_checkout_revisions) | assertionerror: 'classify' != 'human-gate' | fail: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_suite_sensor.fullsuitesensor.test_the_full_unfiltered_suite_command_stays_g
Last failure: Correction limit 3 reached: check-build failed: unit-tests: FAIL: test_gate_names_item_and_checkout_revisions (tests.sofa.test_classification_gate_provenance.ClassificationGateProvenanceTests.test_gate_names_item_and_checkout_revisions) | AssertionError: 'classify' != 'human-gate' | FAIL: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_suite_sensor.FullSuiteSensor.test_the_full_unfiltered_suite_command_stays_g

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
