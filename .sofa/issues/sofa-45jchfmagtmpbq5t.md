---
schema: 1
id: sofa-45jchfmagtmpbq5t
title: promote module docstring contradicts implemented merge-conflict and transient-retry
  flow
type: chore
created: '2026-12-25T06:34:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:7e1217d2f49596ef525423420c78c0b9
links:
- type: duplicates
  target: sofa-yd7ouzvlbo5dnazx
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: src/sofa/promote.py:module docstring
Observed: The high-level workflow documentation describes only review/rework and contradicts the conflict-resolution and transient-retry paths that maintainers and operators must understand.
Expected: The module docstring accurately summarizes the full review/merge workflow: risk audit, adversarial review, merge, merge-conflict resolution, transient merge retry, and review/rework routing.
Evidence: Docstring: "A failing review or merge sends the task back to ``implement`` (rework) on its existing worktree". Same file defines `CONFLICT = "merge-conflict"` with the comment "A conflicted integration is its own cursor: the resolver turn runs between the failed merge and the re-review, so a conflict never parks the change and never forges the merge." `merge_refusal_transient` documents: "A transient refusal must retry the merge step, not rework the implementation". `DELIVERY_CONTRACTS` also includes `risk-audit`, while the module docstring names only `adversarial-review` and `merge`.
Suggested change: Update the module docstring to describe merge-conflict resolution, transient merge retry, and risk-audit before adversarial-review, and distinguish those paths from ordinary review/rework.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `rg -n 'merge-conflict|TRANSIENT_MERGE|risk-audit|A failing review or merge' src/sofa/promote.py` shows the implemented paths beside the outdated docstring sentence; a doc-consistency check should assert the docstring covers `merge-conflict` and transient retry.
Affected paths: src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The module docstring says a failing merge sends the task back to implement, but the module implements a separate merge-conflict cursor between failed merge and re-review, and explicitly retries transient merge refusals instead of reworking. It also omits the risk-audit step that is part of the delivery contracts.
Finding key: promote-module-doc-merge-flow
