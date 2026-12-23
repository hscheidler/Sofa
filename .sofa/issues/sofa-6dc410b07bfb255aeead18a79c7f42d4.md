---
schema: 1
id: sofa-6dc410b07bfb255aeead18a79c7f42d4
title: Serialize delivery admission checks with the claim write
type: task
created: '2026-12-23T02:08:15Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6dc410b07bfb255aeead18a79c7f42d4
links:
- type: parent-child
  target: sofa-eqefqhu7wnbfg27r
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/delivery.py:Delivery.claim
Observed: Capacity, pause and active-run checks are separate reads from the admission/write; two concurrent claims can both pass and insert.
Expected: One atomic admission: BEGIN IMMEDIATE plus a conditional INSERT ... WHERE NOT EXISTS, a capacity reservation row, or a lock/lease around capacity()+claim().
Evidence: Recorded smell: Delivery.__init__ runs CREATE TABLE, claim reads SELECT paused FROM pool and SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled'); capacity() runs CAPACITY_PROBE and re-compares cpu/memory/disk against bundle host_limits. No transaction or lock around the read-then-write admission sequence is described.
Suggested change: Move paused/active-run/capacity checks into the same ledger transaction as the delivery insert; use a conditional insert and return the inserted row, or serialize claims with a reservation/lock.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a concurrent claim test with two SQLite connections and a paused-pool toggle; assert exactly one claim succeeds at capacity limit and none succeeds while paused.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.claim()/capacity() perform separate reads of pool paused state, active runs and host capacity before the claim is recorded. There is no single conditional transaction, so a pause or competing claim can slip between check and write; concurrent workers can oversubscribe the host, and a paused pool can still admit a delivery.
Finding key: delivery-admission-toctou

Pinned intake evidence: {"expected":"One atomic admission: BEGIN IMMEDIATE plus a conditional INSERT ... WHERE NOT EXISTS, a capacity reservation row, or a lock/lease around capacity()+claim().","location":"src/sofa/delivery.py:Delivery.claim","observed":"Capacity, pause and active-run checks are separate reads from the admission/write; two concurrent claims can both pass and insert.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"Delivery.claim()/capacity() perform separate reads of pool paused state, active runs and host capacity before the claim is recorded. There is no single conditional transaction, so a pause or competing claim can slip between check and write; concurrent workers can oversubscribe the host, and a paused pool can still admit a delivery.","sensor":"Add a concurrent claim test with two SQLite connections and a paused-pool toggle; assert exactly one claim succeeds at capacity limit and none succeeds while paused."}
