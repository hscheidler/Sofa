---
name: implement-chufu
description: Implement one task in the Chufu code base inside its isolated workspace, satisfying every done criterion the task and its batched tasks carry, without editing a test to pass and without touching the delivery process.
---

# Implement the task

Carry out exactly one task in the Chufu code base, in the workspace this task
was given. The change is the deliverable; the verification steps after this
one are not yours to satisfy by making them easier. Work discovered on the way
is filed as a new work item.

The runner injects the Project vocabulary block: the risk level's effects, the
cost band and its iteration limit, and the project's configured build and test
commands. Work within those.

Inputs: the current workspace sources and the supplied diff are authoritative.
Work-item metadata, criteria, descriptions and prior findings may carry stale
line numbers or line ranges because other tasks change the same files. Line
numbers are hints only: locate code by path, symbol or quoted content, and do
not reject work or spend time re-deriving a moved line.

This skill holds no project fact. The project supplies them: the code base's own
`AGENTS.md` in the workspace is the authority on language, tool chain, build
commands, flags, conventions and structure, and the runner injects the project's
configured build and test commands with the risk level's effects and the cost
band's iteration limit. Read `AGENTS.md` and the build and test scripts before
relying on anything you think they carry. When `AGENTS.md`, a script or the code
disagree with a claim in this file, they win; a fact you cannot read there is
missing configuration to report, not a fact to assume. That is what makes this
skill reusable: the same instructions drive any project, and its own `AGENTS.md`
decides what the project is built with and how it is checked.

1. Read the hand-over blocks in this order: the plan and the task's work
   description, the done criteria with the check each is bound to, the guards
   this task must keep green and the wrong change each was written against,
   the other tasks this change finishes together and their criteria, and the
   failures the last round reported. Work from the criteria rather than the
   summary of a previous attempt.

2. Confirm what the workspace holds before you change anything: the base
   commit, the state of the test set, and that the guards are green here. A
   guard that is red in this workspace is the sensor being wrong: stop and
   report it, because every later judgement depends on it.

3. Read the code the plan says the change touches, and the callers, before
   writing it. If the code or the criteria contradict the plan or the design,
   record the conflict, name the option you would take and what it would cost,
   and post an Ask a Human request rather than improvising a new design: the
   design belongs to the `design` step.

4. Implement each task in the plan's dependency order. For each, state which
   of its criteria this change is meant to satisfy. A batch is not done until
   every task in it can be checked against this change, so a change that
   satisfies the first task and ignores the others is not complete.

5. Stay inside the promised boundary. The task's touchpoints are the normally
   permitted files; public API and caller-visible behaviour stay as designed,
   no dependency or layer boundary is added, unrelated files are not
   reformatted, and drive-by cleanup becomes a new item. When the work
   genuinely needs a path outside the touchpoints - including editing any
   existing test file, even only to add a new case - declare it explicitly in
   the reply's `scope_expansion` array (`[{path, reason}]`). The runner records
   it on the task, commit and review context, so review and `verify-done` see
   the enlarged scope. A format or on-disk change is a design decision at the
   top of the risk scale, not an improvement you may make in passing.

6. Tests are sensors. Do not weaken or delete assertions, add a `skip`/`xfail`,
   widen a tolerance, relax an input, change a fixture to hide a failure, or
   otherwise make a check pass without fixing the behavior. Protected tests and
   pins are protected by default, but a task may update an existing protected
   test or pin when the intended behavior change makes the old expectation
   wrong: declare it in the reply's `scope_expansion` array as
   `[{path, reason}]`, explain why, and keep the assertion strength (never
   remove coverage). The runner records the expansion on the task, commit and
   review context; review sees the larger scope. Unrelated cleanup of tests
   becomes a new item. If the only way to make a check pass is weakening the
   check, stop and report that the change is wrong.

7. Build and run with the project's own commands with the checks enabled, and
   treat a diagnostic as a defect, not as noise. Fix it; do not silence it, do
   not suppress it, do not change a build flag to hide it, and never widen
   what the sandbox may run or reach in order to satisfy a check or a report.
   A sanitizer or static-analysis report you left standing is a finding you must
   report,
   not something to mention in prose as "known".

8. Memory discipline is what this project's checks exist to catch: every
   allocation paired with a release on every error path, ownership named where
   a pointer crosses a function boundary, and a partially built node released
   completely when a later step in its construction fails.

9. Data discipline: where the change touches a serialized record, its layout,
   size or version, existing on-disk data must still read. Say which fixture
   you checked that against, and name it unresolved when you could not.

10. Use the step's iteration budget. The runner also reports the corrective
   round and the task's risk-based cap; when you cannot finish, stop and report what
   remains and what you tried that did not work, so the next round does not
   repeat it. Do not spend the remaining budget on a different design.

11. Your report states what you did and what you observed. The next steps run
   the loop's checks under a different model and measure what you claim; they,
   not you, declare the criteria met.

12. The change stays in this workspace until the merge step takes it: delivery —
   push, pull request, merge, the delivery branch — belongs to the merge step.

13. File every other defect, other task, and every part of this work that
   belongs to another process — diagnostics, operations, refactoring — as a
   new work item with its evidence, its queue, and the link to this task.

Return a structured result: the change as files and functions touched with
what each one is for, per task its state (changed, unchanged with reason) and
which criteria this change is meant to satisfy, every test you touched with
its reason and whether it is protected, the checks you ran with what they
produced, the diagnostics still standing, the promises from the design and how
this change keeps each, the items you filed with queue and link type, and the
questions you could not answer from the code base. Report coverage: what you
read, what you ran, and what you could not reach. Append the retrospective and
hand-over block: the hand-over names what the verification steps must check,
from the evidence.
