---
name: protect-tests
description: Before implementing a change, verify that the current unit tests can detect a wrong change at each touchpoint, and add the regression guards they lack, so the existing test set is the sensor the implementation step is measured against.
---

# Protect the system against this change

Run before the change exists. Decide whether the current tests would catch a
wrong change at this task's touchpoints, and add the guards they do not have.
Those tests are the regression sensors the implementation step is measured
against. The only edits you make are test additions and one temporary
experiment you revert; the change itself is a later step.

The runner injects the Project vocabulary block: risk levels with their
criteria and effects, and the project's configured build and test commands.
Protect against those; if the block is missing, stop and report a
configuration error.

Inputs: the current workspace sources and the supplied diff are authoritative.
Line numbers or ranges in task metadata, criteria, descriptions and prior
findings are hints only because other tasks change the same files; locate code
by symbol or quoted content and do not re-derive moved lines. You may add test
files and new cases inside existing test files. Editing an existing test file
(including adding a new case to it) is an existing-test edit, so if that path
is not already one of the task's touchpoints declare it in the reply's
`scope_expansion` array (`[{path, reason}]`) and explain why; new test files
need no declaration.

1. Read what must hold after the change: the plan's touchpoints by name, the
   design's promised boundaries (behaviour that stays unchanged, API that
   stays compatible), the done criteria and their checks from `define-done`,
   and the other tasks this change finishes together from `related-tasks`.
   Write down each promise as something a test can be wrong about.

2. Inventory the existing test set around those touchpoints: which tests
   exercise which file, symbol or call path, what each asserts, and how the
   project runs them. Record ids and counts. Only a test the project's
   configured command runs is a sensor; record the rest as dead.

3. Run the current test set against the unchanged code and record its state.
   The baseline must be green. Where it is not, that is a defect against the
   baseline, not something this change caused: report which test is red
   before the change and file it as a new work item, because a red baseline
   makes every later judgement about this change meaningless.

4. Decide per touchpoint whether the current set protects it. A touchpoint is
   protected only if some existing test would fail for a plausible wrong
   change there: a wrong constant, an off-by-one, a dropped edge case, a
   returned pointer no longer freed, a node split that loses a key, a
   serialised record that changes size. Name the wrong change for each
   touchpoint you claim is protected: protection without a named wrong
   change is an unproven claim.

5. Prove the claim, then undo it. Introduce the wrong change you named in a
   scratch copy, run the project's test command, and record whether a test
   failed. Revert it and confirm the tree is unchanged. Repeat for each
   touchpoint. This is the only temporary edit you make, and it is evidence,
   not part of the change. Declare wrong_change: name the wrong change the
   guard catches; never transcribe a preimage into the result. The runner
   proves each guard deterministically by running its case against the
   implementation reverted to base and at head (an optional exact mutation
   is only a fast path).

   When repairing a guard, fix its mechanics from the current head tree, not
   from stale metadata: use the current collected test names and counts, and
   if an exact mutation preimage is not unique in the current file, omit
   `mutation` and rely on `wrong_change` with the deterministic differential
   proof. A guard case must be collected by the configured project test
   command; put a new guard in a new test file when no existing permitted test
   file is safe to extend, and declare `scope_expansion` before editing an
   existing protected test. Do not repeat an identical failing guard state or
   send a stale preimage, count or unregistered case name to another step;
   repair it directly from the supplied head evidence. Do not ask the
   referee or operator for a mechanical path, count, selector or preimage fix.

6. Add a guard for every unprotected touchpoint, and for every promised
   boundary the current set does not pin. Each guard must fail for the wrong
   change you named when the runner reverts the implementation, so the guard
   should assert the required contract or behavior, not the current output.
   - assert the documented contract, the requirement, or a decision item
     never the behaviour the code produces now: a guard written from the
     current output is what lets a wrong change pass
   - pin public API and caller-visible behaviour the design promised to keep
   - where the change is allowed to alter behaviour, guard what must not
     change instead, and name the difference the change is expected to make

7. Never weaken what already exists. Do not delete an assertion, delete a
   test, add a skip, widen a tolerance, relax an input, or change a fixture to
   make a test easier. Prefer adding a new guard, but when the intended
   behavior change makes an existing protected test or pin’s expectation wrong,
   you may update it: declare the path and reason in the reply’s
   `scope_expansion` array (`[{path, reason}]`) so the runner records the
   expansion in task, commit and review context. Keep assertion strength and
   never remove coverage. Where an unrelated existing test is wrong,
   misleading or duplicated, leave it and file a new item with the reason.

8. Keep the protected set protected by default. The acceptance tests that
   encode the done criteria, and every guard you added, are protected; an edit
   to an existing protected test is allowed only under a documented
   `scope_expansion` with a reason, and must not weaken or delete assertions.
   Do not duplicate an acceptance test that already exists: add only what is
   missing, and say which criterion each new test carries, so `verify-done`
   can report per criterion. Also declare any other path needed outside the
   task's touchpoints in `scope_expansion` rather than working around it.

9. Where a touchpoint cannot be guarded at all, say so instead of skipping it
   quietly: name what is missing (no harness for that layer, behaviour that
   depends on state the test cannot set, no documented expectation the
   assertion could pin). That is what raises the change's risk under the
   block's criteria, so a thin-coverage claim must come with the missing
   guard you could not write.

10. File every defect you noticed while reading the test set or the touched
   code, each with its evidence and the queue its origin implies. Work found
   during a step is filed.

Return a structured result: verdict (protected, protected-after-additions,
unprotected-with-reasons), per touchpoint the wrong change you named and
whether an existing test failed for it, every test you added with the wrong
change it catches, and the criterion or promise it carries (guard:
{criterion, path, case, wrong_change, evidence}; mutation is optional and
only a fast path), the baseline state of the existing set, the touchpoints
with no possible guard and what is missing at each, and the new items you
filed with queue and link type. An optional {path,old,new} mutation is a fast
path only; omit it when you cannot copy an exact preimage. Report
coverage: which tests you ran and how many, which commands you ran, and what
you could not reach. State the proof method you used, so a later round's
verdict is comparable. Append the retrospective and hand-over block: the
hand-over names the guards that must still be green after the change, and
`implement` reads it first.
11. A referee directive is a mandatory prompt for this step, not optional metadata.
    Follow its instruction and root_cause exactly; update the guard, evidence and
    protected paths it calls out. Do not return the same failed guard state. A
    repeated referee question is a process failure and will be escalated for
    process review.
