---
name: plan-and-tasks
description: Write an implementation plan for one work item and split it into bounded tasks with dependencies, work descriptions, and machine-checkable done criteria.
---

# Plan and generate tasks

Plan one work item and write the tasks that implement it. Each task is a
complete work order, not a parent of further subtasks. The plan is a guide for
later steps; the code change belongs to implementation. Work that belongs
elsewhere (operations, diagnostics, unrelated defects) is filed as new items
and tracked separately rather than attached as subtasks.

The runner injects the Project vocabulary block: cost bands with their budget
class, `max_iterations`, and the risk level's effects. Plan against those
values. If the block is missing, stop and report a configuration error.

1. Read the work item: its classification (work class, severity, risk, cost
   band), its design and acceptance criteria, its links, and the tasks it
   already has. Record what is already decided rather than deciding it again.
2. Read what a fix would touch: files, components, callers, public API, and
   the tests around them. Record touchpoints by path plus symbol or content;
   line numbers are hints only because parallel tasks move them. A plan built
   from the report instead of the code prices the wrong work.
3. Write the plan as the sequence of changes in the order they must happen,
   at the granularity one agent can finish in a single sitting. State the
   invariants that must hold after each change.
4. Split into tasks. Each task carries: a work description that names what
   changes (files or components, signatures, behaviour), what must hold
   afterwards, and which earlier task it needs. Add the blocking links for
   those needs; tasks with no dependency and no shared file must be able to
   run in parallel. Where two tasks touch the same file, link them in plan
   order: overlap is a dependency, not a merge conflict to resolve later.
   Keep the dependency graph acyclic.
   - Every task must be green on its own head: the build and the full
     unfiltered suite run on the task's revision and must pass before it
     merges. A task may therefore not add an acceptance test for code that
     another task introduces — the suite would be red and it can never merge.
     Keep the test with the change that makes it pass, or with `define-done`
     when that step writes the pre-implementation tests; do not split the
     tests for a change into a task of their own.
5. Keep task size inside the band: a task a single agent cannot finish inside
   the band's budget and `max_iterations` is too big — split it. If the cost
   band implies a different split than the plan does, say so and leave the
   estimate to price the plan; the plan owns the split.
6. Give each task done criteria in the store's schema: `executable` (the
   command and the result that decides it) preferred, `checklist` (an
   assertion an outside verifier evaluates) only where no command can decide
   it. Each criterion names the test or artifact that encodes it and stays
   part of the task's work order; criteria are not materialized as separate
   tracker chores or todo items.
   - Write criteria a verifier can check, not "the code looks right". An
     `executable` criterion's check is one literal shell command runnable from
     the repository root in the task environment: no `cd /source`, no prose,
     no space-separated unittest selector, and no tool or container the
     configured checks do not provide; use the module-qualified test name and
     inline any needed environment variable.
   - The reproduction test stays a criterion and is marked protected: the
     implementer does not edit or delete it directly; a later `protect-tests`
     turn may update an existing protected test or pin only through a
     documented `scope_expansion` with a reason and preserved assertion
     strength.
   - Name what would falsify each criterion, so the verification step has an
     observable to fail against.
7. `define-done` runs before this step: the task's criteria derive from the issue's
   criteria and may not contradict them. If the item carries no `done_criteria`
   block, the dependency was not met: stop and report that `define-done` must run
   first, so the runner runs it and re-runs this step behind it. Issue-level
   criteria come from `define-done` — two criteria sets for one item is how a
   change gets called done against a weaker rule than the one it was planned for.

Report a structured result: the ordered plan, tasks with ids, work
descriptions, touchpoints, done criteria with kind and check, dependencies
and the parallel groups they imply, protected artifacts, provisional criteria,
the estimate versus the split you chose, and open questions. Record decisions
that had real trade-offs through the expert-request block rather than settling
them silently. Report coverage: code read and not read, and tests you could
not run. The runner-appended retrospective and hand-over blocks follow.
