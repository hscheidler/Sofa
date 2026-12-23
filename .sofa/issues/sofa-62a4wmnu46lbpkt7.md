---
schema: 1
id: sofa-62a4wmnu46lbpkt7
title: 'file a work item: audit ledger max_input consumers and either add a version…'
type: chore
created: '2026-12-16T08:29:49Z'
author: sofa
source: null
external_ref: sofa:review-finding:1a8d42a44bef430f0d953a5cfa8fe979d058df4c5debe2e671e7076405c277e3
links:
- type: discovered-from
  target: sofa-390a1de79aaf2434f891b2afa41197f0
attachments: []
---

Independently found by the review of sofa-390a1de79aaf2434f891b2afa41197f0 (pull request #266) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: diwan ledger requests rows (max_input value) written by src/sofa/gateway.py begin_request call (~:613 at head, :598 cited pre-change)
scenario: a consumer of the persistent ledger (report, dashboard or budget audit) reads max_input of a run recorded before head f9543d8d and interprets it as tokens per the documented contract
expected: max_input carries one unit across history, or the unit switch is marked/migrated when the writer changes
observed: rows written at base carry the raw serialized byte count in max_input (old call: begin_request(run, route, bound, output) with bound the raw byte bound); rows written at head carry ceil(bytes/3); no schema change, version marker or migration distinguishes them
evidence: base-versus-head diff of the begin_request call; unchanged module comment stating 'the ledger books max_input as tokens too' (so base rows contradicted the documented contract); diwan persistence established by the repo's own store/ledger tests; no migration in the diff; diwan begin_request body not read (noted unavailable in verification coverage)
suggested fix: file a work item: audit ledger max_input consumers and either add a version marker/migration for the unit switch or record the boundary revision in the ledger documentation
