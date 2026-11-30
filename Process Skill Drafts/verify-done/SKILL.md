---
name: verify-done
description: After a change, verify each done criterion as its own sensor against the change in the workspace, first confirming no test was touched, and score one signal per criterion without fixing anything.
---

# Verify done

Verify one change against the criteria this task carries. You are the verifier:
a different model runs this step than the one that made the change, so nothing
the implementer claims is evidence — run the checks and read the code. Do not
fix, do not change, do not improve: a failing change is reported, and what it
takes to fix it belongs to the next round's implementer.

The runner injects the Project vocabulary block: the risk level's effects, the
cost band and its round limit, the severity level's verification effects, and
the project's configured build and test commands. Score against those, and
stop with a configuration error if the block is missing.

1. Take the change from the workspace itself: diff it against the task's base
   and record the files, the functions, and the size of the change. The
   implementer's summary is a claim to check, never a source of what happened.

2. Check the sensors before the change, because a change that moved a sensor
   is not a change. Compare the protected set — the tests that encode the
   done criteria and the regression guards added before implementation — with
   the state recorded before the change. Any edit, deletion, rename, skip,
   relaxed assertion, widened tolerance, changed fixture, or a test that now
   passes only because its text changed is a hard failure: quote the exact
   line and stop here. Do not judge the change's value at all before this
   check passes, and do not run the change with the altered sensors.

3. Check the same for every other test: nothing in the project's test set was
   removed or weakened by this change. Compare the set's composition and the
   assertions in it, not the count of green results.

4. Check the change stayed in scope: every changed file against the plan's
   touchpoints and the design's promised boundaries. A file outside them is a
   scope violation: report the files and let the next steps decide, rather
   than grading a change you do not understand.

5. Verify each done criterion as its own sensor, one score each. Run the check
   bound to it — a test, a build or analyzer diagnostic, a command and its
   exit status, or a diff property — and record the evidence: the command, its
   exit status, and the output that decides it.
   - a criterion with no bound check is unverifiable: report it as such, never
     as passed, and say so the criterion gets written with a check
   - a check that cannot run here (missing environment fact, dependency, or a
     result that holds on one platform only) is unverifiable with the reason:
     it is neither a pass nor a failure
   - score the criterion for the task it belongs to, so a batch reports which
     task within it failed, not just that the batch failed

6. For a defect, check the reproduction test's obligation, not only its colour:
   red before the change and green after it, and it fails for this defect and
   nothing else. Read the pre-change state from what was recorded before
   implementation; a test that was already green cannot show this defect is
   fixed.

7. Run the project's full checks with every check enabled, and compare
   diagnostics against the pre-change baseline. A new sanitizer or analyzer
   diagnostic is a failure. A diagnostic that no longer appears because a flag
   or a suppression changed is not progress: compare the build configuration,
   not only the output. For a defect, the crash drill the criteria name — the
   reproduction scenario plus the normal paths under the all-checks build —
   must produce no new diagnostic: "it stopped crashing" without that is a
   failure, because the crash may have moved instead of gone.

8. Check the promises the design states, from the diff rather than from the
   prose: public API and caller-visible behaviour that was to stay unchanged,
   serialized format and version where the change is not meant to change it,
   dependency and layer boundaries that were not to be added. A changed public
   API where none was allowed is a failure even when the tests are green.

9. Report what you could not check: the criteria whose check you could not run
   and why, the touchpoints the change did not reach, and the parts of the
   code base you did not read. Unverified is not verified.

10. Do not route and do not decide what happens next. Whether a failure goes
   back to the implementation step or reopens as a fresh item is the runner's
   rule and stays open in the process definition; you emit per-criterion
   signals with their evidence and their severity.

Return a structured result: the integrity verdict with the exact offending
lines when it fails, the scope verdict with files outside the touchpoints, one
score per done criterion with its bound check and evidence and the task it
belongs to, the reproduction test's before and after states, the diagnostics
before and after with the build configuration you compared, each design
promise with what in the diff keeps it, and the list of criteria you could not
verify with the reason for each. Report coverage: what you read, every command
you ran and what it produced, and what you could not reach. The runner-appended
retrospective and hand-over blocks follow your result: the hand-over names the
criterion the next round's implementer must act on and the evidence it was
given.
