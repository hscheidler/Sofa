---
schema: 1
id: sofa-3rtec36mp36fqzgp
title: 'File as its own work item: first grep/read for an existing test that drives…'
type: chore
created: '2026-12-13T12:36:07Z'
author: sofa
source: null
external_ref: sofa:review-finding:44517de5d4cee2eb346e13ec8accf63739784c27694119a4518dadf754b8e4f8
links:
- type: discovered-from
  target: sofa-8934a248302a346d737a656dfd5b4eea
- type: blocks
  target: sofa-zlghu4lbfubcqnyr
attachments: []
---

Independently found by the review of sofa-8934a248302a346d737a656dfd5b4eea (pull request #99) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_project_config_pair_guard.py (all 3 cases); condition under test at src/sofa/project_config.py:521-524
scenario: A future edit drops the binding half of the new elif condition (e.g. becomes `elif db.exists():`) while the ledger and private/operator.json both exist on a rerun: init then refuses a valid state with 'operator binding is missing' although the binding is present.
expected: The mirror refusal fires only when the ledger exists and the binding is absent; a both-present init completes exactly as at base, and a guard case plus an over-broad-condition mutation pin that property.
observed: The three sensor cases cover refusal-without-binding, the prior refusal text, and fresh sizing; none exercises ledger-present WITH binding present. The supplied guard mutations (disable mirror refusal, reword prior text, swap create args) do not include an over-broad-condition mutation, so that wrong change would keep the full suite green. Head code itself is correct - the condition was verified by criteria c7/c8 - so this guards future edits, not a present defect.
evidence: Full read of the supplied test file and the three guard_proofs entries; hunk in the diff. Repo-wide residual unknown: the test_inventory marks most modules as loader placeholders (including this file, which ran in the 595/595 suite), so absence of the both-present scenario elsewhere could not be confirmed from supplied evidence.
suggested fix: File as its own work item: first grep/read for an existing test that drives initialize_config with ledger and operator.json both present, then add a fourth guard case to tests/sofa/test_project_config_pair_guard.py seeding Ledger.create(db, SOFT, HARD) and operator.json, asserting init completes (operator.json rewritten, project.json written, no ValueError), and register an over-broad-condition mutation (`elif db.exists():`) in the guards table.
