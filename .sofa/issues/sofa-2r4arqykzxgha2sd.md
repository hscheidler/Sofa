---
schema: 1
id: sofa-2r4arqykzxgha2sd
title: 'Process review: repeated referee loop for sofa-5302ce481191346d67609225d34305b5'
type: task
created: '2026-12-27T17:54:02Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-5302ce481191346d67609225d34305b5 — Add a sanctioned exclusion list for test modules that fail to import
Resume cursor: protect-tests
Repeated question: guard_repair_stalled | protect-tests | the added guard test failed the checks: unit-tests: fail: test_undeclared_excluded_module_fails_and_declared_one_passes (tests.sofa.test_checks.checktests.test_undeclared_excluded_module_fails_and_declared_one_passes) | assertionerror: false is not true : {'checks': [{'name': 'unit-tests', 'command': 'python -m unittest discover', 'exit': 1, 'diagnostics': ['error: tests.sofa.test_broken (unittest.loader._failedtest.tests.sofa.test_brok
Last failure: the added guard test failed the checks: unit-tests: FAIL: test_undeclared_excluded_module_fails_and_declared_one_passes (tests.sofa.test_checks.CheckTests.test_undeclared_excluded_module_fails_and_declared_one_passes) | AssertionError: False is not true : {'checks': [{'name': 'unit-tests', 'command': 'python -m unittest discover', 'exit': 1, 'diagnostics': ['ERROR: tests.sofa.test_broken (unittest.loader._FailedTest.tests.sofa.test_brok

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
