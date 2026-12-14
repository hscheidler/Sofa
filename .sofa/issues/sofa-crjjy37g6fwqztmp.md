---
schema: 1
id: sofa-crjjy37g6fwqztmp
title: 'No action in this PR: already filed as its own items sofa-qtejj6bf4rnsen2a
  and…'
type: chore
created: '2026-12-13T06:17:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:1e1438fe0ea4c6dab513701b84c2493c2b8a1088cc394f3a41372ca172a319b4
links:
- type: discovered-from
  target: sofa-7145a580da365466dbfaac6efb201142
- type: blocks
  target: sofa-d3akmduv2cbbgktm
- type: blocks
  target: sofa-yxeshioe5j6zu2rq
attachments: []
---

Independently found by the review of sofa-7145a580da365466dbfaac6efb201142 (pull request #81) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:477-481 (head, pre-existing)
scenario: Fresh repo; first initialize_config answers soft/hard 20/25; compare diwan.report(ledger_path(repo))['pool'] with the limits written to operator.json.
expected: The pool created by the first init carries the operator-approved soft/hard limits, matching operator.json.
observed: At head the first init creates the pool 1/1 while operator.json records the answered limits; the new test deliberately avoids asserting first-init pool values (snapshot compare) because this divergence is owned by other items.
evidence: Task description states :481 creates 1/1 at head; the new test stores a snapshot instead of hardcoding 20e12/25e12 (tests/sofa/test_profile.py:423-426); items sofa-qtejj6bf4rnsen2a and sofa-rishqutmfcvxpjmg already track the divergence, and the PR's stated design promise keeps it there. Source read was by the runner/implementer; not re-executed in this step.
suggested fix: No action in this PR: already filed as its own items sofa-qtejj6bf4rnsen2a and sofa-rishqutmfcvxpjmg; consumer analysis and severity belong to their triage. This change pins only the rerun-no-resize contract and is correct as scoped.
