---
schema: 1
id: sofa-p5tvhau25kfnl2fg
title: 'File as its own work item: validate or normalize closed_at at the…'
type: chore
created: '2026-12-15T08:20:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:ae0cee9dfa5b83889ac8b8841c2b86f07a5f8444a97ea664dc6ad051af42dd0f
links:
- type: discovered-from
  target: sofa-a6813d75274bc0fb4af5e2f21715640a
- type: blocks
  target: sofa-5eavlp466ua52t2y
attachments: []
---

Independently found by the review of sofa-a6813d75274bc0fb4af5e2f21715640a (pull request #168) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/storage.py:31-38 (_shape flat closed_at) and the Store.update set-path; demonstrated by tests/sofa/test_planning_malformed_closed_at.py _closed_row
scenario: An import, migration or manual write persists a closed row whose closed_at is a malformed string ('not-a-timestamp'), None, or a naive ISO stamp; the value round-trips into every subsequent read of the flat field.
expected: The write boundary validates or normalizes closed_at to an aware ISO-8601 UTC stamp (or rejects the write), so no reader of the persisted field can ever encounter an unparseable value.
observed: store.update(..., set={'closed_at': 'not-a-timestamp'}) and closed_at=None are persisted verbatim (suite 780/780 proves the round-trip into the record the reader sees); _shape passes the field through flat with no validation; every reader must defend itself — the dedupe pool reader did not until this change fixed it.
evidence: Executed suite 780/780 including the new guard cases that write malformed/None/naive stamps through the real Store API; C5 mutation proof confirms the flat _shape contract unchanged; no validation logic in the diff or the described storage layer.
suggested fix: File as its own work item: validate or normalize closed_at at the Store.update/close write boundary (reject or coerce to aware UTC ISO), or provide one shared strict parser all closed_at readers use. Must not hold this pull request.
