---
schema: 1
id: sofa-zgtxf6ehhft772zt
title: 'Filed as its own work item: either probe for the requests table and degrade…'
type: chore
created: '2026-12-14T13:57:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:42719b57132d07306b5b0c8cea223323b18d10663aa80971da7d28b427cf40f2
links:
- type: discovered-from
  target: sofa-ce7875cda876c609913812441462918e
- type: blocks
  target: sofa-uyzgtkfekxkgiczg
- type: duplicates
  target: sofa-wrtn4bvemhq7qhqx
attachments: []
---

Independently found by the review of sofa-ce7875cda876c609913812441462918e and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py - _ledger cost/requests query after the runs read (unchanged from base); reachable for a ledger file holding a runs table but no requests table
scenario: An operator points the report at a ledger file where the runs table exists but the requests table does not (half-created ledger, or a foreign database that happens to contain a runs table); the report raises sqlite3.OperationalError: no such table: requests instead of rendering figures.
expected: The read path treats ledger-shape problems uniformly: after this change a missing runs table degrades to empty figures, while a missing requests table on the same file still crashes the report command.
observed: Base and head both raise for this state: the diff hardens only the missing-runs-table case (the _has_runs_table probe) and leaves the requests query unconditional, so the asymmetry survives the change. The crash predates this diff (the same file raised OperationalError at the requests query on base), so it is not caused by this change and must not hold this pull request; filed as its own robustness work item.
evidence: Base and head _ledger (diff context): the runs read is guarded by the new probe; the subsequent SELECT json_extract(route,'$.provider'), ... FROM requests GROUP BY 1,2 has no table check; recent_runs reads only the runs table and is unaffected for this shape. Static trace of the head code; no execution channel in this step.
suggested fix: Filed as its own work item: either probe for the requests table and degrade cost figures to empty in that state, or record the narrow contract (only a missing runs table degrades) in the _ledger docstring; one added probe or comment-level, no behavior change for well-formed ledgers - must not gate this pull request.
