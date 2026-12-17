---
schema: 1
id: sofa-auonacxh7ajveprx
title: 'File as its own work item: pin the half-created-ledger degradation with a
  test…'
type: chore
created: '2026-12-15T14:30:35Z'
author: sofa
source: null
external_ref: sofa:review-finding:711fff42fc5540ef27d904d4dfaf1d33ff7ebcaca9512ef506d70a2c9581ca84
links:
- type: discovered-from
  target: sofa-1a6cf739b96720e72d12e6f9e32a050c
- type: blocks
  target: sofa-mxtbgogi6b5an4vn
attachments: []
---

Independently found by the review of sofa-1a6cf739b96720e72d12e6f9e32a050c (pull request #215) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py _ledger cost query (base ~:181); behavior now changed by this diff's requests-column guard
scenario: Ledger file where the writer created the runs table but crashed before creating the requests table (or vice versa); operator runs the sofa status report.
expected: A half-created ledger should degrade to reporting the readable half (or a documented empty answer) rather than crashing the read-only report command.
observed: At base, a ledger file with the runs table but no requests table raises sqlite3.OperationalError (no such table: requests) out of _ledger; a ledger with requests but no runs returns {} and blanks readable cost. Head degrades both to reporting the readable half. The crash existed on main before this change; this change replaces it with graceful degradation rather than causing it.
evidence: Base _ledger (src/sofa/report.py:173-184 at base) queries requests unconditionally after the runs-table guard; head diff comments name the half-created-ledger case, and head suite 1004/1004 shows no test pins the raise, so the behavior was unpinned before this change.
suggested fix: File as its own work item: pin the half-created-ledger degradation with a test each for runs-only and requests-only ledgers, or decide the report should surface a schema diagnostic instead of silent degradation.
