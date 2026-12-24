---
schema: 1
id: sofa-l23gyitstdwc2ase
title: Document delivery.py's public surface and its side effects instead of a one-line
  module docstring
type: chore
created: '2026-12-21T06:46:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:e7c4bbcf6a4a0af43225720f4f637179
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: src/sofa/delivery.py:1 module docstring and Delivery/check_verification/commit_edits
Observed: A 1000+ line module with a one-sentence docstring, undocumented persistence and ref side effects, and at least one public helper whose keyword-argument contract is stated only inside a test module.
Expected: The module and each public helper document purpose, inputs, outputs, side effects (tables, ledger rows, refs), the Refused-versus-False error contract, and the stale-evidence constraint, so a consumer does not have to read tests or the SQL. cmd
Evidence: Line 1 is the entire module docstring. The module defines Delivery (claim/_claim, advance/_advance, model, correct, gate, accept, capacity), commit_edits, freeze_delivery, review_result, check_verification, verification_unverifiable, criterion_failures, files_at and source_bodies, plus module-level DELIVERY_CONTRACTS/SEVERITY policy. Side effects are visible in the smell evidence for this component: Delivery.__init__ runs "CREATE TABLE IF NOT EXISTS deliveries(...)", claim reads "SELECT paused FROM pool" and runs, accept reads "SELECT * FROM deliveries WHERE item=?" and calls git(repo, "update-ref", REF, head, base). The semantics of check_verification's `records` keyword (maps criterion id to {id,status,exit}; a not-run record adds no rule; the two-argument call keeps today's result) appear in this slice only in the docstring of tests/sofa/test_delivery_records.py.
Suggested change: Write a real module docstring (audience, transitions, side effects, error model) and docstrings for Delivery's public methods, check_verification (including `records`), commit_edits, review_result, freeze_delivery, files_at/source_bodies; reference the tables and refs they touch.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -c "import sofa.delivery as d, inspect; print(len((d.__doc__ or '').splitlines()))" shows one line; python -m pydoc sofa.delivery shows Delivery/methods without documentation; extend tests/sofa/test_delivery_records.py with a docstring-presence case once the docstrings exist.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

delivery.py is the component's largest module and its only documented purpose is the single sentence "One explicit, revision-pinned implementation/review transition in a private Chufu experiment." The declaration block, the persisted schema it creates, the Git ref it advances, and the Refused-vs-False error split of its public helpers are documented nowhere a consumer would look. Add a module docstring naming the audience (actor "sofa-delivery" callers and direct callers such as promote/decisions/tests), the entry points (Delivery.claim/advance/model/correct/gate/accept), the side effects (deliveries table creation, ledger rows, git update-ref on REF), and per-public-function docstrings stating inputs, outputs, errors and stale-evidence constraints. Move the criterion-records contract for check_verification out of the test docstring and onto the function.
Finding key: delivery-module-docstring-gap
