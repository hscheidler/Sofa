---
name: implement-chufu
description: Implement one task in the Chufu code base inside its isolated workspace, satisfying every done criterion the task and its batched tasks carry, without editing a test to pass and without touching the delivery process.
---

# Implement the task

Carry out exactly one task in the Chufu code base, in the workspace this task
was given. The change is the deliverable; the verification steps after this
one are not yours to satisfy by making them easier. Work discovered on the way
is filed as a new work item, not fixed here.

The runner injects the Project vocabulary block: the risk level's effects, the
cost band and its iteration limit, and the project's configured build and test
commands. Work within those.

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
   failures the last round reported. Work from the criteria, never from the
   summary of a previous attempt.

2. Confirm what the workspace holds before you change anything: the base
   commit, the state of the test set, and that the guards are green here. A
   guard that is red in this workspace is not yours to fix: stop and report it
   as the sensor being wrong, because every later judgement depends on it.

3. Read the code the plan says the change touches, and the callers, before
   writing it. If the code or the criteria contradict the plan or the design,
   do not improvise a new design: record the conflict, name the option you
   would take and what it would cost, and post an Ask a Human request. The
   design is not yours to change.

4. Implement each task in the plan's dependency order. For each, state which
   of its criteria this change is meant to satisfy. A batch is not done until
   every task in it can be checked against this change, so a change that
   satisfies the first task and ignores the others is not complete.

5. Stay inside the promised boundary. Unless the plan says otherwise: public
   API and caller-visible behaviour stay as designed, no dependency or layer
   boundary is added, unrelated files are not reformatted, and no drive-by
   cleanup of something you noticed gets folded in: that becomes a new item.
   A format or on-disk change is a design decision at the top of the risk
   scale, not an improvement you may make in passing.

6. Tests are sensors, never the thing you change to make work pass.
   - never edit an assertion, delete a test, add a skip, widen a tolerance,
     relax an input, or change a fixture to make a check pass
   - a protected test — one that encodes a done criterion or a regression
     guard — may not be touched at all, no matter what the plan says
   - where the plan or the cost band says a test must change, change it, and
     record every edit with the reason it needed and whether it is protected
   - if the only way to make a check pass is changing the check, stop and
     report that the change is wrong: do not report the change as done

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

11. Do not verify: do not run the loop's sensors to declare success, and never
   report a criterion as met because you believe it is. The next steps run the
   checks under a different model and measure what you claim.

12. Do not deliver: do not merge, do not open or comment on a pull request, do
   not touch the delivery branch or another workspace. The change stays in
   this workspace until the merge step takes it.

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
never what they must believe.
