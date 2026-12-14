---
schema: 1
id: sofa-xbbsuk4zkbkhew3h
title: 'File as its own work item (must not hold this PR): add a corrupt-file case
  —…'
type: chore
created: '2026-12-13T09:08:05Z'
author: sofa
source: null
external_ref: sofa:review-finding:8a9c72351c9f62ee61f31f2f5899a9ace476ce339bc0de92ace398c8c6e2105e
links:
- type: discovered-from
  target: sofa-e80447106a89540cfeaa0e35496022fa
- type: blocks
  target: sofa-drqghgihcw27v2om
attachments: []
---

Independently found by the review of sofa-e80447106a89540cfeaa0e35496022fa (pull request #88) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py:107-118 (_ledger) and :139-155 (recent_runs) raising boundary; tests/sofa/test_report_tableless_ledger.py (no corrupt-file case)
scenario: Operator points the report/dashboard at a ledger file that exists but is not a valid SQLite database (truncated copy, stray bytes): _ledger and recent_runs raise sqlite3.DatabaseError 'file is not a database'. That raise is the decided boundary (the task forbids an except-wrapper), yet no test pins it.
expected: The deliberately-raising malformed/locked-ledger boundary is pinned by a test, so a future edit that adds an except sqlite3.OperationalError wrapper or otherwise swallows the error cannot land with the suite green.
observed: tests/sofa/test_report_tableless_ledger.py covers only the zero-byte and foreign-schema fixtures; no case feeds a non-SQLite file. The raise boundary is enforced only by the diff's structure and review, not by the suite. The gap predates this change and the change neither caused nor worsened it.
evidence: Supplied new test module fixtures: write_bytes(b"") and a real db with CREATE TABLE other; no corrupt-file fixture anywhere in the diff or guard list; _has_runs_table docstring states 'a locked or malformed ledger still surfaces its own error'; task text explicitly rejects the except-wrapper.
suggested fix: File as its own work item (must not hold this PR): add a corrupt-file case — write fixed invalid bytes to the ledger path, assert sqlite3.DatabaseError propagates from _ledger and recent_runs and path.read_bytes() is unchanged.
