---
schema: 1
id: sofa-7kueaaqm4bpan52l
title: 'File a small follow-up item: add a launch case on a repo without a controller…'
type: chore
created: '2026-12-15T12:59:45Z'
author: sofa
source: null
external_ref: sofa:review-finding:8d10cbc35a198c20760b5f0e0c86bc7dc1c11bc2e9cf299afb66023854c08d3b
links:
- type: discovered-from
  target: sofa-27536c6b9bd4e9aac83395775b0a582e
attachments: []
---

Independently found by the review of sofa-27536c6b9bd4e9aac83395775b0a582e (pull request #202) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/controller.py launch() (mkdir hunk at config = state_dir(repo))
scenario: A future edit to launch's early sequence (or to state_dir/lock acquisition) removes or reorders the state-directory creation; launch on a repo with no prior launch or init regresses to the base-revision FileNotFoundError at lock acquisition before any configured check reports.
expected: The fresh-repo launch path, touched by this change's mkdir addition, is pinned by an executed check so the improved behavior cannot silently regress.
observed: The mkdir line executes inside the suite's launch-path case but no case drives launch on a repo lacking the controller state directory, so the specific surface this addition fixes is unpinned; the gap predates this change (base had no fresh-repo launch case either) and is not caused by it.
evidence: diff 0c5988b..02bb9d7 (src/sofa/controller.py mkdir hunk; tests/sofa/test_launch_reconcile.py seeds Store(repo) records before launch, so the state directory already exists in that run); runner check records 1007/1007; no fresh-repo launch case in test_inventory.
suggested fix: File a small follow-up item: add a launch case on a repo without a controller state directory asserting launch reaches the configured init gate (project_store 'sofa init' reporting) instead of a lock-acquisition FileNotFoundError.
