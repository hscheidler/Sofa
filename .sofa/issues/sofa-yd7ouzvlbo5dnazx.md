---
schema: 1
id: sofa-yd7ouzvlbo5dnazx
title: promote.py module docstring documents a workflow that omits its own merge-conflict
  cursor
type: chore
created: '2026-12-21T06:46:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:64c87f8ac7b8b72a028866257bdc419f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: src/sofa/promote.py:1 module docstring vs CONFLICT/CONFLICT_CONTRACT/CONFLICT_ROUNDS/Promoter.validate
Observed: The documented lifecycle contradicts the implemented one for the conflicted-merge case: the docstring folds conflict into "failing merge -> rework", the code inserts a distinct cursor with an unresolvable/retry/escalate outcome and no implementation-correction charge.
Expected: The module docstring names every cursor the module defines (adversarial-review, merge, merge-conflict, and the rework/gate outcomes), states what each charges and where it can escalate, so the documented flow matches Promoter.validate's dispatch.
Evidence: Docstring: "One worker per step, claimed from the pull-request queue: ``adversarial-review`` fans out ... then ``merge`` re-runs the project checks, merges through the forge API ... A failing review or merge sends the task back to ``implement`` (rework) on its existing worktree; a correction limit opens a human gate for the operator." The module then declares REVIEW="adversarial-review", MERGE="merge", CONFLICT="merge-conflict", CONFLICT_CONTRACT ("You resolve a merge conflict with main ..."), CONFLICT_ROUNDS = 2 with the comment that an unresolved conflict parks for a person, and Promoter.validate dispatches on 'risk-audit' | REVIEW | MERGE | CONFLICT.
Suggested change: Rewrite the module docstring as a short state list: adversarial-review -> merge, merge -> merge-conflict on a conflicted integration, merge-conflict -> review/rework/park after CONFLICT_ROUNDS, review/merge failure -> rework or human gate.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Compare the docstring with `grep -n '^REVIEW\|^MERGE\|^CONFLICT\|if step ==' src/sofa/promote.py`; add a case/check asserting the module docstring mentions each cursor constant name.
Affected paths: src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The module docstring is the closest thing this component has to a specification of the review/merge lifecycle, and it describes only adversarial-review, merge, rework and gate. The module in fact defines a third cursor, CONFLICT = "merge-conflict", with its own contract text, a two-round cap and an operator-escalation outcome, and Promoter.validate dispatches to resolve_conflict on it. A maintainer or operator reading the docstring will expect a conflicted merge to become a rework, which the code explicitly does not do (no implementation correction is charged, the branch is kept and the resolver retries). Enumerate the cursors and their transitions, including the round cap and escalation.
Finding key: promote-docstring-missing-conflict-cursor
