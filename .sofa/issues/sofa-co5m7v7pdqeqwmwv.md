---
schema: 1
id: sofa-co5m7v7pdqeqwmwv
title: 'Add a targeted test: fresh init answering 20/25 (pool 20*10**12/25*10**12),…'
type: chore
created: '2026-12-12T22:01:49Z'
author: sofa
source: null
external_ref: sofa:review-finding:0b51d0e802cbe6eb847455634f0813302e6bd091f62fb61d451a1f678083379d
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py initialize_config ledger branch (head, the 'if not db.exists():' block); tests/sofa/test_profile.py (c1/c3 cases)
scenario: Operator reruns 'sofa init' on an existing project (ledger and operator.json both exist) and answers limit values different from the carried pair; or a future edit moves Ledger.create outside the db.exists() guard.
expected: An existing ledger pool keeps its operator-approved limits on rerun (only a fresh ledger is sized), exactly as the change's own comment claims ('an existing pool keeps its limits, so a rerun cannot silently raise the spending authority'); a test should pin that claim.
observed: No test pins it. c1 exercises only a fresh ledger; c3's rerun answers the carried (equal) values, so an accidental resize to the carried pair would be invisible, and c3 asserts only operator.json, never the pool. The invariant is intact today (static reading of the diff context) but rests on no executed sensor.
evidence: Diff context shows Ledger.create remains inside 'if not db.exists():' at head and at base; c3's assertion set reads operator.json only and performs no pool read after the rerun; c1 has no rerun half.
suggested fix: Add a targeted test: fresh init answering 20/25 (pool 20*10**12/25*10**12), then a second initialize_config answering explicit different values (e.g. 50/50); assert operator.json records 50/50 AND diwan.report(ledger_path(repo))['pool'] is still (20*10**12, 25*10**12), pinning that a rerun never resizes an existing pool.
