---
schema: 1
key: process
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- project
- architecture
- component-controller
- component-planner
- component-delivery
- labels-and-cursors
- triggers
supersedes: []
---

The process overview: the workflow graphs, the queues they read and write, and the order steps are claimed in.
Entry node — start here for "which step runs when, and on what queue?".

  Definition            config/process/process.sofa.yaml (graphs + per-step mechanism/role/skill); the
                        normative text is docs/design/process-definition.md
  Intake                internal-intake: separate-defects -> dedupe
  Planning               enhancement: understand-problem -> scope-check -> design -> classify -> define-done -> plan-tasks
                        internal-defect: reproduce -> bisect-blame -> diagnostic-coverage -> classify -> define-done -> plan-tasks
                        imported-refactoring / imported-ktlo: classify-indirect -> define-done -> plan-tasks
  Delivery               implement: worktree -> related-tasks -> protect-tests -> implement -> check-build
                        validate-and-merge: adversarial-review -> merge
  Producers (not scheduled)  ktlo-producer, refactoring-producer, self-improvement (need the trigger engine)
  Queue and cursor       see labels-and-cursors
  Who claims a step      component-controller (ready(), ordered_steps())
  Who runs a step        component-planner (planning steps), component-delivery (implement/validate steps)

A step is model or compute (mechanism); model steps get a skill and a route, compute steps run a command. The
entry step of each process (separate-defects, worktree) is claimed by its queue alone, with no cursor.
