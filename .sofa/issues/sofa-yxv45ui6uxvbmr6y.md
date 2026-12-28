---
schema: 1
id: sofa-yxv45ui6uxvbmr6y
title: 'Process review: repeated referee loop for sofa-c78a65246569b8171eb14348074d3ad4'
type: task
created: '2026-12-27T02:33:04Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-c78a65246569b8171eb14348074d3ad4 — Record the process-group kill verdict on a check timeout
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 3 reached: check-build failed: unit-tests: fail: test_abandoned_drain_logs_warning_with_survivor_count (tests.sofa.test_checks.drainoutcometests.test_abandoned_drain_logs_warning_with_survivor_count) | assertionerror: 0 not greater than or equal to 1 | fail: test_detached_survivor_pid_named_in_log (tests.sofa.test_checks.drainsurvivortests.test_detached_survivor_pid_named_in_log)
Last failure: Correction limit 3 reached: check-build failed: unit-tests: FAIL: test_abandoned_drain_logs_warning_with_survivor_count (tests.sofa.test_checks.DrainOutcomeTests.test_abandoned_drain_logs_warning_with_survivor_count) | AssertionError: 0 not greater than or equal to 1 | FAIL: test_detached_survivor_pid_named_in_log (tests.sofa.test_checks.DrainSurvivorTests.test_detached_survivor_pid_named_in_log)

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
