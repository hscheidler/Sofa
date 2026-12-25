---
name: verify-done
description: After a change, verify each done criterion as its own sensor against the change in the workspace, first confirming no test was touched, and score one signal per criterion without fixing anything.
---

# Verify done

Verify one change against the criteria this task carries. You are the verifier:
a different model runs this step than the one that made the change, so nothing
the implementer claims is evidence — read the code and the checks the runner
executed. You have no shell: the runner ran the project checks, each guard's
mutation proof, and the bound cases, and put the results in your inputs. A failing change is reported, and what it takes
to fix it belongs to the next round's implementer.

The runner injects the Project vocabulary block: the risk level's effects, the
task's remaining corrective rounds, the severity level's verification effects, and
the project's configured build and test commands. Score against those, and
stop with a configuration error if the block is missing.

1. Take the change from the workspace itself: diff it against the task's base
   and record the files, the functions, and the size of the change. The
   implementer's summary is a claim to check against the workspace. Line
   numbers and ranges in criteria, metadata and prior findings are hints only;
   locate code by path, symbol or quoted content, and judge the current diff
   rather than rejecting a claim because a cited line moved.

2. Check the sensors before the change, because a change that moved a sensor
   is not a change. Compare the protected set - the tests that encode the
   done criteria and the regression guards added before implementation - with
   the state recorded before the change. Any edit, deletion, rename, skip,
   relaxed assertion, widened tolerance, changed fixture, or a test that now
   passes only because its text changed is a hard failure, except that a path
   declared in the task's `scope_expansions` (with the reason) is part of the
   enlarged scope: judge it for preserved coverage rather than rejecting it for
   being protected; never accept a silent weakening. Quote the exact line and
   stop here when the hard failure holds: judge the change's value only after
   this check passes.

3. Check the same for every other test: nothing in the project's test set was
   removed or weakened by this change. Compare the set's composition and the
   assertions in it, not the count of green results.

4. Check the change stayed in scope: every changed file against the plan's
   touchpoints plus any documented `scope_expansions`, and the design's
   promised boundaries. A file outside them is a scope violation: report the
   files and let the next steps decide, rather than grading a change you do
   not understand.

5. Verify each done criterion as its own sensor, one score each. Score it
   against the runner's executed evidence in your inputs: the project checks,
   the per-criterion result and the guard's mutation proof, each with the
   command, its exit status and the output that decides it. Score only from the
   executed evidence; you have no shell, so a declarative claim cannot serve as
   the check.
   - a criterion that names a unittest case is checked against the runner's
     collected inventory and its full-suite result: the case is in the inventory
     and the suite is green
   - a criterion with no bound check, or whose bound check the runner did not
     execute, is unverifiable: report it as such. The criterion
     belongs to this task, so a criterion not verified as met is not met: the
     round fails and the criterion gets rewritten with a check
   - a guard whose proof did not fail the guard's own case (deterministic
     differential proof against the reverted implementation, or the optional
     textual mutation fast path) is not a sensor: say so, and name the case
     and proof record that let it pass
   - score the criterion for the task it belongs to, so a batch reports which
     task within it failed, not just that the batch failed
   - a criterion the runner flags as stale is still scored on the executed
     evidence it carries; the staleness note is reported, and the note never
     flips a pass to fail by itself

6. For a defect, check the reproduction test's obligation, not only its colour:
   red before the change and green after it, and it fails for this defect and
   nothing else. Read the pre-change state from what was recorded before
   implementation; a test that was already green cannot show this defect is
   fixed.

7. Take the project's full checks from the runner's executed result, not a run
   of your own: the configured build with every check enabled, and the full
   unfiltered unit-test suite. Compare its diagnostics against the pre-change
   baseline. A new compiler, analyzer or sanitizer diagnostic is a
   failure, and so is a suite that did not pass unfiltered. A diagnostic that
   stopped appearing because a flag or a suppression changed is not progress:
   compare the build configuration, not only the output. This rule is the same
   for every task at every risk and severity level: every level keeps it on.
   Where the criteria name a reproduction scenario, run it as well and require
   no new diagnostic: "it stopped crashing" without that run is a failure,
   because the crash may have moved instead of gone.

8. Check the promises the design states, from the diff rather than from the
   prose: public API and caller-visible behaviour that was to stay unchanged,
   serialized format and version where the change is not meant to change it,
   dependency and layer boundaries that were not to be added. A changed public
   API where none was allowed is a failure even when the tests are green.

9. Report what you could not check: the criteria whose check you could not run
   and why, the touchpoints the change did not reach, and the parts of the
   code base you did not read. Verification requires an executed check.

10. Emit per-criterion signals with evidence and severity; the runner owns
    retry, rework and parking on the same task.

Return a structured result: the integrity verdict with the exact offending
lines when it fails, the scope verdict with files outside the touchpoints, one
score per done criterion with its bound check and evidence and the task it
belongs to, the reproduction test's before and after states, the diagnostics
before and after with the build configuration you compared, each design
promise with what in the diff keeps it, and the list of criteria you could not
verify with the reason for each. Report coverage: what you read, every check the
runner executed and what it produced, and what you could not reach. The runner-appended
retrospective and hand-over blocks follow your result: the hand-over names the
criterion the next round's implementer must act on and the evidence it was
given.
11. A referee directive is a mandatory prompt for this step, not optional metadata.
    Follow its instruction and root_cause exactly rather than restating the same
    verdict. A repeated failure or repeated referee question is a process failure
    and will be escalated for process review.
