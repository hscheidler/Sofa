---
schema: 1
id: sofa-bhouflyewhnttwiy
title: File a small work item to update criterion c7's expected text to the current…
type: chore
created: '2026-12-14T23:28:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:b889a442362e93d8297bde664d369859c6602c584657567dbdbf67ad2c8c8b92
links:
- type: discovered-from
  target: sofa-d43bcd064cec07d8de2ebf13ca81ee5a
attachments: []
---

Independently found by the review of sofa-d43bcd064cec07d8de2ebf13ca81ee5a (pull request #157) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: task sofa-d43bcd064cec07d8de2ebf13ca81ee5a verification criterion c7 expected text (authored before the current tree, not part of this diff)
scenario: A later verifier reads c7's literal expectation 'full suite 756/756 pass (baseline 755 pass, 1 fail = c1)' against a tree whose baseline is 784/784 and whose post-change suite is 787/787.
expected: Criterion text matches the tree it gates: current pass counts and baseline, or a count-agnostic expectation (exit 0 and no new failure versus the recorded baseline).
observed: Expected text names 756/756 with baseline 755+1; the executed discover run reports 787/787 with baseline 784/784. The ~29-test gap accumulated from other work before this change; the criterion's operative expectation (exit 0, no new failure) holds and the verification step recorded a substance pass.
evidence: checks[2] unit-tests counts {passed: 787, total: 787, exit 0}; guards c7 evidence 'Baseline today: 784/784 pass; the stale 756/756 (1 fail = c1) note in c7 no longer matches the tree'; verification record c7 verdict pass on substance.
suggested fix: File a small work item to update criterion c7's expected text to the current counts (787 pass, baseline 784) or make it count-agnostic ('exit 0; no new failure versus the recorded baseline'). This is pre-existing-unrelated task metadata, not a defect of this pull request, so it must not hold the merge.
