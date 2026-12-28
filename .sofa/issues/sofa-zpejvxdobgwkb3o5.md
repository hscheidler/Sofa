---
schema: 1
id: sofa-zpejvxdobgwkb3o5
title: Reuse compiled conformance fixture and split multi-behavior delivery tests
type: chore
created: '2026-12-25T06:50:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:0bbdde47b498fa4b51e074f84ab840c8
links:
- type: duplicates
  target: sofa-jeaoljkzikwy2jba
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery / DeliveryGatePersonContract / MergeApprovalRouting / ReviewResumeAfterKill
Observed: Each test class/method rebuilds substantial native/git fixtures and runs many behaviors in one long scenario, multiplying subprocess and build work across the conformance suite.
Expected: The expensive compiled/git template is built once and cloned per test, while small focused tests assert individual transitions; the suite's runtime and subprocess count are visibly bounded.
Evidence: Smell records report three test methods repeating the same ~55-line fixture setup (C++ CMake PROJECT, two git repos, token creation, ledger, full advance prelude), a single CompiledDelivery method over 200 lines covering many behaviors, and real CMake builds plus os.fork/SIGSTOP/SIGKILL and a 30s stop timeout. No durations were available, so impact is structural rather than measured.
Suggested change: Introduce a module/class fixture that builds the CMake and git template once, copies it into each test's TemporaryDirectory, and factors the repeated source/issues/state/repo/ledger setup into a helper. Split the long CompiledDelivery scenario by behavior so each test exercises a smaller path.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run `time python -m unittest tests.sofa.delivery_conformance` and count git/cmake subprocess invocations before and after refactoring; assert the fixture build occurs once per class/module rather than once per test method.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The delivery conformance suite repeatedly builds a fresh C++ CMake project and git repository pair for multiple classes and methods, then drives a 200+ line multi-stage scenario. Compilation, git setup, process forking, and polling are expensive test-setup work repeated for independent assertions; this increases CI wall time and makes the suite's performance sensitive to subprocess scheduling. Extract a shared read-only fixture factory (compile once, copy the built tree/repos per test) and split independent behaviors into smaller test cases.
Finding key: delivery-conformance-heavy-fixture
