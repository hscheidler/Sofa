---
schema: 1
id: sofa-qwkinrecy7koyvhg
title: 'File a separate work item: add a unit-boundary note or migration stamp for…'
type: chore
created: '2026-12-16T08:30:15Z'
author: sofa
source: null
external_ref: sofa:review-finding:8f2e775ccb8926e408e87fac90240e9555d56f1577d3847768f7aefaf3f85ea1
links:
- type: discovered-from
  target: sofa-390a1de79aaf2434f891b2afa41197f0
- type: duplicates
  target: sofa-62a4wmnu46lbpkt7
attachments: []
---

Independently found by the review of sofa-390a1de79aaf2434f891b2afa41197f0 (pull request #266) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: diwan ledger rows written by sofa.gateway._completion begin_request call (src/sofa/gateway.py:613 area; historical rows in existing project ledgers)
scenario: An operator or future consumer reads max_input from a ledger containing rows booked before this change (denominated in raw serialized bytes) together with rows booked after it (denominated in token estimates) and compares or aggregates them against context_tokens as if one unit.
expected: A reader of max_input can tell which unit a row carries, or the column holds one unit throughout.
observed: Rows written before head f9543d8d carry raw byte counts (the base code booked `bound` despite its own comment claiming tokens); rows written after carry token estimates. No migration marker or unit annotation exists. Settlement compares per-request reported tokens only against that request's booked value, so no evidenced current consumer misreads; the exposure is to future aggregation/reporting code.
evidence: Diff hunks: base `ledger.begin_request(run, route, bound, output)` vs head `ledger.begin_request(run, route, token_estimate(bound), output)`; base comment 'the ledger books max_input as tokens too' contradicted base code (comment from diff context at src/sofa/gateway.py:289-293). tests/sofa/planning_conformance.py fixture comment documents live settlement enforcement of the booked bound. No report/dashboard case in the head inventory aggregates max_input across rows (report cases read cost figures and migration of error columns). Evidence gap: diwan begin_request/settlement source not supplied, so absence of any cross-row max_input consumer is reasoned from the supplied test inventory, not read in source.
suggested fix: File a separate work item: add a unit-boundary note or migration stamp for ledger max_input (rows before sofa-390a1de79aaf2434f891b2afa41197f0 are bytes; from head f9543d8d they are token estimates), and record the check that confirms no current consumer aggregates max_input across the boundary (read diwan and sofa.report for max_input reads).
