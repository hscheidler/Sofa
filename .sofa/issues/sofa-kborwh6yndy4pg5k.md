---
schema: 1
id: sofa-kborwh6yndy4pg5k
title: File as its own work item (the staged second half this task explicitly scopes…
type: chore
created: '2026-12-15T16:42:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:8469fe59e8cc70ac5a5c836fba671c1c4fd9fd2dad66340063fb96a041bc986c
links:
- type: discovered-from
  target: sofa-68bf105819d15cac8864f472861acca4
- type: blocks
  target: sofa-sqxhfsioyw4rsl6e
attachments: []
---

Independently found by the review of sofa-68bf105819d15cac8864f472861acca4 (pull request #242) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/checks.py run_criteria (unchanged by this diff); doc source config/skills/process/define-done/SKILL.md revision bullet and src/sofa/planning.py CONTRACTS['define-done']
scenario: An author follows the new guidance and pins a done criterion to a named commit sha while the premise is not yet wired into execution: run_criteria executes the criterion's command in the candidate tree exactly as before, the written record carries no revision (pinned by RecordShapeTests), and the criterion is satisfied on evidence about the candidate tree, not the pinned commit.
expected: A criterion asserting the state of a named commit is checked at that commit (or, until execution is wired, the pending gap is stated where authors are told to pin).
observed: At head the revision field is validated and stored but is inert at execution: no criterion's revision reaches run_criteria and no record reveals a pin, so a pinned premise is silently indistinguishable from an unpinned one.
evidence: Diff: every revision line is an addition in runner.py/planning.py and src/sofa/checks.py is untouched; RecordShapeTests pins the seven-key record shape; guard proof pass for the checks.py mutation; C0-gap-pin-no-revision declares the gap pinned, not fixed; SKILL.md and contract text instruct pinning without a pending-enforcement caveat.
suggested fix: File as its own work item (the staged second half this task explicitly scopes out): wire run_criteria to execute sha-pinned criteria at their pinned revision and surface the pin in the record, or until wired, add a one-clause pending-enforcement caveat to the SKILL.md and CONTRACTS revision guidance. Must not hold this pull request.
