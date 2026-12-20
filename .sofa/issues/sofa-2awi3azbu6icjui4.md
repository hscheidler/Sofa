---
schema: 1
id: sofa-2awi3azbu6icjui4
title: Let protect-tests edit broken guard tests without an operator gate
type: chore
created: '2026-12-17T07:55:36Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Retrospective evidence (last 24h): protected-test/guard ownership rules still collide with repair. Examples from recent runs: implement was told to fix a guard in tests/sofa/test_review_resume_sandbox_guards.py or tests/sofa/test_calibration_floor_guard.py but the file was outside permitted touchpoints; guard-repair gates opened because protect-tests tests 10cd9b and 40ea2d had wrong assumptions; protect-tests was constrained from editing existing guard tests even when the test itself was broken (e.g. an AST assertion checking the wrong node); operator touchpoint additions were needed for 05d18, 679a and d519c8.

Change: make guard-test repair self-service for the protection step: when a guard is a declared sensor in impl.guards and fails because the test itself is wrong, allow protect-tests to edit/repair that test file without requiring an operator gate or touchpoint edit, while keeping verify-done's test-integrity review and the rule that implement may not touch protected tests. Auto-include declared guard test paths in the protect-tests permitted set.

Acceptance: protect-tests can edit a broken declared guard test and re-prove it in one episode; implement still cannot edit protected tests; verify-done integrity/review still sees the test diff; regression test covers a broken guard test repaired without operator intervention.
