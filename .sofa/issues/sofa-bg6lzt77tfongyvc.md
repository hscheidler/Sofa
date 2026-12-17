---
schema: 1
id: sofa-bg6lzt77tfongyvc
title: 'File as its own work item: pin select_model raising Refused(''classifier not
  in…'
type: chore
created: '2026-12-17T00:04:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:88c055b4836e74dfd251632a4efe277c1e06dc65d41a251cc8f0f6b0bb9ebd6c
links:
- type: discovered-from
  target: sofa-0354d6a4a4ef693f293f8d673be1fb71
attachments: []
---

Independently found by the review of sofa-0354d6a4a4ef693f293f8d673be1fb71 (pull request #309) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_planner.py select_model final Refused branch (present at base d4c271e as the outside-deployments refusal; preserved by the rewrite)
scenario: A worker slot names an id that is neither a pools.classification member nor a classifier_deployments key.
expected: Refused('classifier not in approved pool') — the only guard between an unapproved slot name and a silent gateway rebase.
observed: No case in the head inventory pins the refusal, and the diff deletes no test, so the pin was missing at base too; this change rewrote the function but neither added nor removed the refusal surface.
evidence: Runner-collected inventory at head 4c0556f8 lists no select_model-refusal case; diff removes no test.
suggested fix: File as its own work item: pin select_model raising Refused('classifier not in approved pool') for an unapproved slot; it must not hold this pull request.
