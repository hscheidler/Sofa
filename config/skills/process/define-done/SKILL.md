---
name: define-done
# Revision pin caveat (pinned by tests/sofa/test_process_guidance_guards.py): a revision records which revision the check was pinned to, and the pin is not yet enforced - run_criteria still runs the check against the candidate tree.
description: Define what done means for one work item - the design of the best solution, the criteria the finished product must meet, and the pre-implementation acceptance tests that must pass before code changes, scaled by the risk of the change.
---

# Define done

For one work item, decide what done means before anyone tries to achieve it. The
acceptance tests you write are the sensor the implementation step works against,
and the implementation is the next step's.

The runner injects the Project vocabulary block: risk levels with their
criteria and effects, cost bands, and the project's configured build and test
commands. Define against that block. If it is missing, or a risk level has no
criteria, stop and report a configuration error instead of choosing.

1. Read the work item: its class, severity, risk, cost band, reproduction, and
   its links. Record what is already decided — the design, a criterion, an
   existing failing test — rather than deciding it again. A `done` block already
   on the item is the record of the last pass: read it, extend it, and say
   which field you changed.

2. Write the design: the best solution you can support from the code base, not
   a wish. Name the alternative you rejected and why, the components and files
   the fix would touch, and where its boundaries sit: which behaviour stays
   unchanged, which API stays compatible, which existing test still has to
   pass. A design that cannot be checked against the code base is not a
   design: mark it unresolved and route the question to Ask a Human.

   A change that only makes a string or a contract truthful resolves by matching
   the realised system - remove or correct the stale name - not by adding a stub.
   Registering a real surface (a new subcommand, an API) is that surface's own
   item's work: a minimal placeholder added here ships a half-built command and
   duplicates the item that already owns it.

3. Derive the criteria from the requirement rather than the symptom. Each one is
   about the finished product: "the reported scenario
   no longer produces the reported symptom", "this behaviour still holds after
   the change", "this function returns the documented range for these inputs".
   Order them so the cheapest check runs first.

   When the change adds or changes a caller-visible surface - a CLI subcommand,
   a public function, an API endpoint - at least one criterion must EXECUTE that
   surface: run the command, call the function, hit the endpoint. A criterion
   that only asserts the surface's text or its help listing is the symptom, not
   the requirement: "the usage line names every subcommand" stays green while
   the named command crashes on its first line. Every named surface gets a
   criterion that runs it.

4. Make every criterion machine-checkable. For each, name the check that
   measures it: a test, a build warning, a static analyzer diagnostic, a
   command with its exit status, or a diff property. An `executable` check is
   one literal shell command runnable from the repository root in the task
   environment: no `cd /source`, no prose instructions, no space-separated
   unittest selector, and no dependency on a container, tool or env var that
   the project checks do not provide. Use a module-qualified unittest case
   name and put any required environment assignment in the same command; use
   `checklist` only when no command can observe the contract. A criterion with
   no executable check is a prose note and is not accepted by the next step.
   Pin each check to a documented contract, requirement, or a decision item. Where nothing
   documents the expectation, record the ambiguity and route it to Ask a
   Human instead of choosing one: guessing lets a test assert the symptom and
   stay green through a fix. A revision pin (a sha recorded beside a
   criterion) records intent only: until execution is wired, `run_criteria`
   still runs the pinned check against the candidate tree, so the pin is
   recorded and not yet enforced; the pinned check is never validated by
   running the sha.
   Say so in the criterion rather than implying the check ran at the pinned
   revision.

   Name each criterion's artifact by path plus symbol, content or section.
   Line numbers and line ranges are hints only: parallel tasks change the same
   files and move them, so a later step must locate code by content/symbol and
   must not fail a criterion because a cited line moved.

   A criterion whose check asserts the state of a named commit carries
   `revision`: the full 40- or 64-hex, lowercase commit sha it was pinned to. Pin when the claim
   is about that commit ("the guard is red at <sha>"); leave `revision` out
   when the claim is about the candidate tree the step runs in ("the suite is
   green here"). The field is optional, and recording it does not move the
   check: `run_criteria` still runs every executable check in the candidate
   worktree, so the pin is evidence a later step reads, not enforcement.

   A value that is not 40 lowercase hex - a short sha, an abbreviation, a
   mixed-case or non-string value - is refused by name when the answer is
   validated: such a value would read as pinned while resolving against
   nothing, which is worse than no pin at all.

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
     review step reports any edit to one. A later `protect-tests` turn may
     update an existing protected test or pin only when the intended behaviour
     change makes its expectation wrong, by declaring the path and reason in
     `scope_expansion` and preserving assertion strength; the implementer does
     not edit protected tests directly

6. Follow the risk level's effects for the acceptance set; the block's scale is
   the one to use. The block names exactly one switch for this step: `acceptance_tests_pre_implementation`.
   Write the pre-implementation acceptance tests only when that effect says true,
   and the keys are the switches, not a rank of the level names.

   The build rule is the same for every task at every level: the project's
   configured build, with every check its command enables (the static analyzer,
   the sanitizers, the option flags the project's build scripts carry), and its
   full unfiltered unit-test suite must pass on the candidate revision without a
   new compiler, analyzer or sanitizer diagnostic. Record the exact commands and
   what they enable. State the expected result as the pass condition - exit zero,
   the full unfiltered suite, zero failures, no new compiler, analyzer or
   sanitizer diagnostic - and never as an absolute suite count. An absolute count
   drifts with every added test and turns a correct pass into a recorded fail;
   the runner records the counts, so the prose never pins one. Quote a count
   only as a counter-example that avoids the unittest output form the guard
   test forbids, never as the expected result. A change that
   "stops crashing" without that run is unproven: the diagnostic is what shows
   whether the defect moved or hid, and every level keeps this rule on.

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
change, the project's build and full unit-test commands with the checks they
enable and the no-new-diagnostic rule that applies to every task, the
risk you assigned with the criteria that met it, the criteria with no check and
the tasks with no criterion, and the questions routed to Ask a Human. Report
coverage: what you read and ran, which tests exist now and which you added,
and what you could not reach. Append the retrospective and hand-over block:
the design is a decision worth recording, and this is what the implementation
step reads first.
