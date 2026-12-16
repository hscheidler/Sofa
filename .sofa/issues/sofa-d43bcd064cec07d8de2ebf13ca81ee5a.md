---
schema: 1
id: sofa-d43bcd064cec07d8de2ebf13ca81ee5a
title: Carry the item's impl.branch into the fetched ref set
type: task
created: '2026-12-14T12:08:24Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d43bcd064cec07d8de2ebf13ca81ee5a
links:
- type: parent-child
  target: sofa-poiefmsadjqbecbf
- type: validates
  target: sofa-6b580b01701dd5c4d8b9cb24825cdd88
- type: validates
  target: sofa-fad814a4e81fa0cf0e792864e68be155
- type: validates
  target: sofa-3e53bc329e51666a53fa48d3ff0dc8d1
- type: validates
  target: sofa-4f8ea9b89e4420d8fa443fb02f799e76
- type: validates
  target: sofa-04b3621be88490bc36798aade10094dc
- type: validates
  target: sofa-e2e79d27b1b4cee81a5dc9c5ea54c0fb
- type: blocks
  target: sofa-8a9ea1e7fb21829d6d4de639a6f02177
attachments: []
---

In runner.py:563, the ref text passed to referenced_branches is title+"\n"+description only, while the prompt at runner.py:578 carries full metadata (incl impl.branch). Add the item's carried branch only: read `carried = ((item["metadata"] or {}).get("impl") or {}).get("branch")` and pass `title+"\n"+description+"\n"+str(carried or "")` to referenced_branches. Do not pass whole metadata or encode(data): that would fetch any sofa/task-* token anywhere in metadata and break least privilege (research.py:37 docstring, test_runner.py:142 scope intent). No change to research.py: referenced_branches (research.py:183-193) keeps its origin-only filter and returns [] for an absent ref, so an absent carried branch fetches nothing and snapshot (research.py:235-247) stays revision-only. Extract a small module-level helper in runner.py, e.g. referenced_branch_text(title, description, metadata), used at the :563 call, so the construction is testable without dispatch. Extend tests/sofa/test_runner.py class SnapshotBranchTests: (a) temp repo with refs/remotes/origin/sofa/task-sofa-<32hex> exists only in metadata.impl.branch; helper output + referenced_branches returns that branch and snapshot diff shows the branch change; (b) metadata.impl.branch with no origin ref: referenced_branches returns [], snapshot revision-only, no fetch. Existing test_a_named_task_branch_is_carried_into_the_snapshot (test_runner.py:114-157) must keep passing unchanged.
