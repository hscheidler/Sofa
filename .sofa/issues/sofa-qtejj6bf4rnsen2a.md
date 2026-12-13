---
schema: 1
id: sofa-qtejj6bf4rnsen2a
title: 'Separate work item, never part of this PR: on rerun with an existing ledger,…'
type: chore
created: '2026-12-12T21:14:35Z'
author: sofa
source: null
external_ref: sofa:review-finding:85a03fe1ef0d3a0b13f03ec50fd1f74259dddaf2a788a9eafefdd75a6cb88c09
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
- type: duplicates
  target: sofa-co5m7v7pdqeqwmwv
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py, initialize_config rerun path (existing-ledger branch, head ~:474-489)
scenario: Operator reruns sofa init on a project whose ledger already exists and types soft/hard different from the pool's current limits (e.g. 5/5 when the pool holds 20/25). initialize_config skips Ledger.create (db.exists() is true), rewrites operator.json with soft_limit_usd=5, hard_limit_usd=5, and reports success, while the ledger pool still enforces the original 20/25.
expected: When the ledger exists, a rerun whose answered limits differ from the immutable pool either refuses, or requires explicit confirmation and records the divergence — the operator binding must not silently disagree with the enforced pool.
observed: Pool keeps its limits by stated design (head comment 'an existing pool keeps its limits') while operator.json is unconditionally rewritten with the newly answered values; after a lowered rerun the binding records 5/5 but the ledger still blocks only at the old hard limit, so the recorded spending authority is a fiction in the overspend direction.
evidence: Base 9b0a2256 and head 7116e4cc behave identically for an existing ledger: in both, Ledger.create runs only when the db is missing and the operator.json write carries the answered soft/hard (base: explicit kwargs; head: **limits). The divergence is therefore already on main and not caused by this change; this change only fixes the fresh-init half (pool 1,1 → answered limits) and narrows the mismatch window. Reachability is real: the rerun prompts show carried defaults but accept any typed value, and nothing compares the answers with the pool.
suggested fix: Separate work item, never part of this PR: on rerun with an existing ledger, compare the answered soft/hard with the pool's current limits and refuse (or require explicit confirmation that logs the divergence) before rewriting operator.json; also document that recovering a mis-sized pool requires deleting both the ledger and operator.json, since deleting only the ledger trips the 'operator binding exists but ledger is missing' raise.
