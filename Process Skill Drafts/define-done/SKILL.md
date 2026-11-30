---
name: define-done
description: Define what done means for one work item - the design of the best solution, the criteria the finished product must meet, and the pre-implementation acceptance tests that must pass before code changes, scaled by the risk of the change.
---

# Define done

For one work item, decide what done means before anyone tries to achieve it. Do
not implement, fix, or refactor: the acceptance tests you write are the sensor
the implementation step works against, and the work is the next step's.

The runner injects the Project vocabulary block: risk levels with their
criteria and effects, cost bands, and the project's configured build and test
commands. Define against that block. If it is missing, or a risk level has no
criteria, stop and report a configuration error instead of choosing.

1. Read the work item: its class, severity, risk, cost band, reproduction, and
   its links. Record what is already decided — the design, a criterion, an
   existing failing test — and do not decide it again. A `done` block already
   on the item is the record of the last pass: read it, extend it, and say
   which field you changed.

2. Write the design: the best solution you can support from the code base, not
   a wish. Name the alternative you rejected and why, the components and files
   the fix would touch, and where its boundaries sit: which behaviour stays
   unchanged, which API stays compatible, which existing test still has to
   pass. A design that cannot be checked against the code base is not a
   design: mark it unresolved and route the question to Ask a Human.

3. Derive the criteria from the requirement, not from the symptom. Each one is
   about the finished product, never about the change: "the reported scenario
   no longer produces the reported symptom", "this behaviour still holds after
   the change", "this function returns the documented range for these inputs".
   Order them so the cheapest check runs first.

4. Make every criterion machine-checkable. For each, name the check that
   measures it: a test, a build warning, a static analyzer diagnostic, a
   command with its exit status, or a diff property. A criterion with no
   check is a prose note and is not accepted by the next step. Pin each check
   to a documented contract, requirement, or a decision item. Where nothing
   documents the expectation, record the ambiguity and route it to Ask a
   Human instead of choosing one: guessing lets a test assert the symptom and
   stay green through a fix.

5. Write the pre-implementation acceptance tests. These run before the code
   changes: they define what a change must prove.
   - a reproduced defect already has its failing test from the reproduce step:
     that test is the criterion; do not write a second one for the same
     symptom
   - an enhancement, a refactoring, or a defect without a reproduction has
     none: write the test that must go from red or absent to green, and run
     it now to record which it is
   - write the tests the code base can already pass too, as regression guards:
     the public API and caller-visible behaviour the design promised to keep.
     Run those now: a guard that is not green before the change guards the
     wrong thing
   - keep the guards in the project's protected set, never in the code under
     test: an agent must not edit an acceptance test to make it pass, and the
     review step reports any edit to one

6. Scale the acceptance set by the risk level, from the block's effects. Do not
   invent your own scale. A low-risk change gets the defect's test and one
   API guard; the level's criteria decide, and if the test set you can build
   does not satisfy the level's effect, raise the risk to the level your
   evidence supports and say why. The block names the switches for the level:
   `crash_drill` and `acceptance_tests_pre_implementation`. Add the crash drill
   when its level's effect says `crash_drill: true`, and pre-implementation
   acceptance tests only when that effect says true; never rank level names
   against each other, those keys are the only switches. The crash drill runs
   the reproduction scenario and the normal paths under
   the project's debug build with the checks the configured build command
   enables (the static analyzer, the sanitizers, the option flags this
   project's build scripts carry), and require no new diagnostic. A change
   that "stops crashing" without this is unproven: the sanitizer diagnostic is
   what shows whether the crash moved or hid.

7. Bind the criteria to the tasks. Name which criterion each task in the plan
   can be checked against, and which criterion can only be checked at the end.
   `plan-and-tasks` runs later; if it has not planned yet, name the criteria by
   content and mark the binding pending. A criterion no task can be checked
   against is how a loop-back hides: report it.

8. File the work you found here instead of folding it in: a defect you noticed
   while reading, or an unrelated requirement this design would break.

Report a structured result: the design with its rejected alternative and
boundaries, the criteria each as check plus source plus the task or end-state
it belongs to, the acceptance tests you wrote with their path and observed
state before the change, the regression guards with their state before the
change, the crash drill as the exact command with the checks it enables, the
risk you assigned with the criteria that met it, the criteria with no check and
the tasks with no criterion, and the questions routed to Ask a Human. Report
coverage: what you read and ran, which tests exist now and which you added,
and what you could not reach. Append the retrospective and hand-over block:
the design is a decision worth recording, and this is what the implementation
step reads first.
