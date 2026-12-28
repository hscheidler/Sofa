---
schema: 1
id: sofa-5iiqik3iue2jldth
title: 'Process review: repeated referee loop for sofa-9e7ac83e1c42e39f68f0948419f267c1'
type: task
created: '2026-12-27T04:58:45Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-fwhvhpvfxr3ok62a
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-9e7ac83e1c42e39f68f0948419f267c1 — Report human-gate count over live questions and expose stale waiters separately
Resume cursor: protect-tests
Repeated question: guard_repair_stalled | protect-tests | the added guard test failed the checks: unit-tests: fail: test_c9_the_base_revision_planning_module_carries_no_citation_gate (tests.sofa.test_citation_gate.gapconfirmationtests.test_c9_the_base_revision_planning_module_carries_no_citation_gate) | assertionerror: '' is not true : c9 check needs git to read src/sofa/planning.py at the base revision | fail: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_
Last failure: the added guard test failed the checks: unit-tests: FAIL: test_c9_the_base_revision_planning_module_carries_no_citation_gate (tests.sofa.test_citation_gate.GapConfirmationTests.test_c9_the_base_revision_planning_module_carries_no_citation_gate) | AssertionError: '' is not true : C9 check needs git to read src/sofa/planning.py at the base revision | FAIL: test_the_full_unfiltered_suite_command_stays_green (tests.sofa.test_closed_at_full_

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
