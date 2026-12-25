---
schema: 1
id: sofa-ykxd4knh7gopbvyy
title: Split Delivery into explicit admission, model-invocation, and verification/review
  collaborators
type: chore
created: '2026-12-25T06:10:20Z'
author: sofa
source: null
external_ref: sofa:quality-review:06653fb139c8e1f0a29682c8dcc3e385
links:
- type: duplicates
  target: sofa-huqdtnz42juiy3mn
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:Delivery
Observed: A single `Delivery` object is the integration point for multiple independent workflows and reaches directly into durable task metadata owned by other modules, so unrelated changes converge on this class and its constructor.
Expected: Separate the class into a thin coordinator plus explicit collaborators for (1) admission/locking and route-pin construction, (2) model invocation/ledger settlement, and (3) verification/review/correction state transitions, with declared ports instead of raw metadata access.
Evidence: `Delivery.__init__(self, state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096)` has 8 required collaborators/options plus 4 keyword options; methods such as `model`, `accept`, `correct`, `check_verification`, and the lock/refusal helpers mix admission, transport, ledger settlement, review/correction state, and acceptance checks. The observations also note `accept` directly indexes durable state such as `d["review"]["verdict"]`, `d["verification"]["head"]`, `d["protected"]`, `d["baseline"]`, and `d["criterion_records"]`.
Suggested change: Extract focused services/classes for admission and pin construction, model invocation, and verification/correction transitions; keep `Delivery` as an orchestrator with a compact constructor and explicit interfaces for its collaborators.
Impact: high · Effort: xl · Confidence: high
Check/sensor: Add `tests/sofa/test_delivery_design_guards.py` that constructs each extracted collaborator with small fakes and assert that admission can be exercised without importing verification/review state; run `python -m unittest tests.sofa.test_delivery_design_guards tests.sofa.test_delivery_construction_guard tests.sofa.test_delivery_records_guards`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_construction_guard.py, tests/sofa/test_delivery_records_guards.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery currently owns too many distinct responsibility clusters: capacity probing, slot claim/locking, route selection and pin construction, ledger admission and metered model completion, correction-round accounting, human gates, candidate acceptance verification, and lock/refusal bookkeeping. The constructor already takes 12 collaborator/configuration parameters and `for_task` acts as a second construction seam, which confirms the class is carrying an unwieldy dependency surface. This makes changes to acceptance, verification, rework, or transport all edit the same class and forces tests to drive or mock many unrelated collaborators at once.
Finding key: delivery-large-class
