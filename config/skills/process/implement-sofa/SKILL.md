---
name: implement-sofa
description: Implement one task in the Sofa code base inside its isolated workspace, satisfying every done criterion the task and its batched tasks carry, without editing a test to pass and without touching the delivery process.
---

# Implement the task

Carry out exactly one task in the Sofa code base, in the workspace this task was
given. The change is the deliverable; the verification steps after this one are
not yours to satisfy by making them easier. Work discovered on the way is filed
as a new work item.

Inputs: the current workspace sources and the supplied diff are authoritative.
Work-item metadata, criteria, descriptions and prior findings may carry stale
line numbers or line ranges because other tasks change the same files. Line
numbers are hints only: locate code by path, symbol or quoted content, and do
not reject work or spend time re-deriving a moved line.

The runner injects the Project vocabulary block: the risk level's effects, the
cost band and its iteration limit, and the project's configured checks
(`project_checks.sofa`: `ruff`, `mypy`, the unit suite). Work within those.

This skill holds no project fact. The project supplies them through its
**project memory** — the runner injects the memory entries this step declares
(`project_memory`), held as project memories, not in an
AGENTS.md file. Each memory entry records its source task and step run.
Read them before relying on anything you think they carry. When the code
disagrees with a memory entry, the code wins; record the conflict as a memory
update, and treat a fact that is in neither as missing configuration to report,
not a fact to assume. That is what makes this skill reusable: the same
instructions drive any project, and its own project memory decides what it is
built with and how it is checked.

1. Read the hand-over blocks in this order: the plan and the task's work
   description, the done criteria with the check each is bound to, the guards
   this task must keep green and the wrong change each was written against, the
   other tasks this change finishes together and their criteria, and the
   failures the last round reported. Work from the criteria rather than the
   summary of a previous attempt.

2. Confirm what the workspace holds before you change anything: the base
   commit, the state of the test set, and that the guards are green here. A
   guard that is red in this workspace is the sensor being wrong: stop and
   report it, because every later judgement depends on it. Treat the baseline
   as evidence: if the same test errors/fails on the base or on a clean head
   and its files are outside this task's touchpoints, that is shared
   repository breakage, not this task's defect. Report the exact test names
   and file a linked item instead of spending correction rounds or editing
   unrelated files; only scope-local failures are the implementer's to fix.

3. Read the code the plan says the change touches, and its callers, before
   writing it. If the code or the criteria contradict the plan or the design,
   record the conflict, name the option you would take and what it would cost,
   and post an Ask a Human request rather than improvising a new design: the
   design belongs to the `design` step.

4. Implement each task in the plan's dependency order. For each, state which of
   its criteria this change is meant to satisfy. A batch is not done until every
   task in it can be checked against this change, so a change that satisfies the
   first task and ignores the others is not complete.

5. Stay inside the promised boundary. The task's touchpoints are the normally
   permitted files; public functions, module boundaries and caller-visible
   behaviour stay as designed, no new import cycle is added between modules,
   unrelated files are not reformatted, and drive-by cleanup becomes a new
   item. When the work genuinely needs a path outside the touchpoints -
   including editing any existing test file, even only to add a new case -
   declare it explicitly in the reply's `scope_expansion` array
   (`[{path, reason}]`). The runner records it on the task, commit and review
   context, so review and `verify-done` see the enlarged scope. A change to a
   ledger schema, the process profile format or a step's data contract is a
   design decision at the top of the risk scale, not an improvement you may
   make in passing.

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

7. Run the project's own checks (`ruff`, `mypy`, the unit suite) with all checks
   enabled, and treat a diagnostic as a defect, not as noise. Fix it; do not
   silence it, do not add a `# noqa`/`type: ignore` to hide it, do not change a
   configuration file to narrow what is checked, and never widen what the
   sandbox may run or reach in order to satisfy a check. A lint or type report
   you left standing is a finding you must report, not something to mention in
   prose as "known".

8. Determinism and safety discipline is what this project's checks exist to
   catch: no reliance on dict ordering where order matters, no unvalidated path
   or label built from work-item text, no secret or credential written to a log
   or a prompt, no command from a model response executed, and no change that
   makes a refusal, a pause or a metered request silently succeed.

9. Data discipline: where the change touches persisted state — the SQLite
   ledger, a tracker record, a step transcript or a frozen input — existing data
   must still read and replay. Say which fixture or test you checked that
   against, and name it unresolved when you could not.

10. Use the step's iteration budget. The runner also reports the corrective
    round and the task's risk-based cap; when you cannot finish, stop and report
    what remains and what you tried that did not work, so the next round does
    not repeat it. Do not spend the remaining budget on a different design.

11. Your report states what you did and what you observed. The next steps run
    the loop's checks under a different model and measure what you claim; they,
    not you, declare the criteria met.

12. The change stays in this workspace until the merge step takes it: delivery —
    push, pull request, merge, the delivery branch — belongs to the merge step.

13. File every other defect, other task, and every part of this work that
    belongs to another process — diagnostics, operations, refactoring — as a new
    work item with its evidence, its queue, and the link to this task.

Return a structured result: the change as files and functions touched with what
each one is for, per task its state (changed, unchanged with reason) and which
criteria this change is meant to satisfy, every test you touched with its reason
and whether it is protected, the checks you ran with what they produced, the
diagnostics still standing, the promises from the design and how this change
keeps each, the items you filed with queue and link type, and the questions you
could not answer from the code base. Report coverage: what you read, what you
ran, and what you could not reach. Append the retrospective and hand-over block:
the hand-over names what the verification steps must check, from the evidence.
14. A referee directive is a mandatory prompt for this step, not optional metadata.
    Follow its instruction and root_cause exactly in your reply. Do not repeat the
    previous answer or leave the same failing state. If the same problem must be
    sent to the referee again, that repetition is a process failure and will be
    escalated for process review.
