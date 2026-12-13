---
schema: 1
id: sofa-pprwloesqpgrnyce
title: 'Separate work item: on initialize_config with an existing ledger, compare
  the…'
type: chore
created: '2026-12-12T20:12:05Z'
author: sofa
source: null
external_ref: sofa:review-finding:ee8066b636b139e7635321865dae126367ec084236f8607a353bd1a93d9ac5f3
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
- type: duplicates
  target: sofa-qlepp77dop25ytjw
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:452-456 (fresh-init guard and Ledger.create call) and the reused-operator.json path at src/sofa/project_config.py:429-430
scenario: init crashes or is cancelled between Ledger.create(...) and the operator.json write (disk full, interrupt, later-step failure): a ledger exists with no binding. The next init run takes the reused path — db.exists() is true, so both ledger creation and the binding-missing guard are skipped — and writes operator.json from the newly answered limits. End state: the ledger gate enforces the pool recorded by the crashed run while the binding records different soft_limit_usd/hard_limit_usd, silently. The same end state holds for any base-era install whose ledger still carries the 1,1 placeholder while its binding records 20/20: no rerun path resizes an existing pool.
expected: A rerun or recovery init either reconciles the existing ledger's pool with the resolved/recorded limits or fails with explicit guidance, mirroring the existing 'operator binding exists but ledger is missing; restore it before running' guard, so pool and binding cannot silently disagree.
observed: The pool is written exactly once, only when the ledger is absent (src/sofa/project_config.py:452-455); every later init keeps the old pool regardless of the binding's recorded limits, and no diagnostic warns on the disagreement. Still open as a design gap of the surrounding path; this change did not cause it and does not make it more reachable.
evidence: Diff base 9b0a2256..head 47a07b2: the only product change is the Ledger.create argument line; the guard structure, create-before-binding ordering, and skip-if-exists recovery are identical at base, where the mismatch was already reachable (placeholder pool 1,1 vs limits recorded in operator.json). Static reading of head source; no reproduction executed.
suggested fix: Separate work item: on initialize_config with an existing ledger, compare the pool against the resolved/recorded limits and either reconcile it or fail with guidance like the binding-missing guard; add a migration for base-era placeholder ledgers (pool 1,1) to the binding's recorded soft_limit_usd/hard_limit_usd.
