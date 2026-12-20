---
schema: 1
key: architecture
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- inventory
- labels-and-cursors
- budget-model
- process
- design-decisions
- documentation
- component-controller
- component-runner
- component-planner
- component-delivery
- component-gateway
- component-store
- component-ledger
- component-config
- component-quality
supersedes: []
---

Sofa drives a project's own backlog through planning, implementation and merge on the project's own Git
repository, metered and deterministic. It never merges without a verifier and a protected-test pass.

Flow: ottoman backlog (.sofa/issues) -> controller scheduler -> planning steps (planner model + read-only
/source inspection) -> diwan reservation/spend ledger (.sofa/ledger.db) -> delivery (implement/delivery/
promote on a worktree) -> merged branch.

Process graphs are in config/process/process.sofa.yaml:
  internal-intake:    separate-defects -> dedupe
  enhancement:        understand-problem -> scope-check -> design -> classify -> define-done -> plan-tasks
  internal-defect:    reproduce -> bisect-blame -> diagnostic-coverage -> classify -> define-done -> plan-tasks
  imported-refactoring/imported-ktlo: classify-indirect -> define-done -> plan-tasks (ktlo also assess-finding)
  implement:          worktree -> related-tasks -> protect-tests -> implement -> check-build
  validate-and-merge: adversarial-review -> merge

Follow the graph: component-* notes give each part's role and files; schema-ottoman and schema-diwan give the
data; labels-and-cursors and budget-model give the vocabulary and the money. Or start from inventory.

Entry nodes: architecture (this note, how the system is shaped), project (the project's guidelines and
conventions), process (the steps and queues), inventory (where files live).
