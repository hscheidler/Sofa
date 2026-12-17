---
schema: 1
id: sofa-c2rf5fxiqzfqv37k
title: Reconcile stale criterion counts and line references before verification
type: chore
created: '2026-12-17T07:55:13Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Retrospective evidence (last 24h): criteria and touchpoints routinely carry stale numbers, stale line ranges, or contradicted expectations. Recent examples: criterion text says BYTES_PER_TOKEN_FLOOR = 3 while the head/guard require 2; guard narratives cite 917/917 while checks report 918/918; verification packets carry earlier-round counts (14 tests, 1127 passed / 2 errors); touchpoint promote.py:554-562 while the actual hunk is 1437-1536; criterion literal expectation contradicts the task's own fixture instruction.

Change: add a deterministic criterion freshness/reconciliation pass before verify-done/review (or annotate the verification packet) that compares numeric counts and file:line references in done_criteria/guard evidence against the current head and flags or refreshes stale values without rewriting semantic expectations. Record any operator-visible staleness note instead of forcing models to guess benign drift.

Acceptance: stale count/line references are detected or refreshed deterministically; semantic criteria are not silently changed; verify/review packets expose stale criteria explicitly; regression tests cover count drift, line drift and contradictory criterion text.
