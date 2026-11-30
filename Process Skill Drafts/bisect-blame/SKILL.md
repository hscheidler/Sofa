---
name: bisect-blame
description: Find which change introduced an already-reproduced defect; identify the introducing revision and mark that change defective so its step runs and cost are attributed to it. Runs only after reproduce.
---

# Bisect the defect

Find which change introduced one already-reproduced defect, and mark that
change defective. Do not fix the defect and do not change the code base: the
reproduce step's failing test is the sensor; this step only attributes the defect
to the change that introduced it. It runs only after `reproduce` — bisecting
needs the scenario — and is skipped for work that has no reproduction.

The runner injects the reproduction artifact (the failing scenario as a command
or test id, the environment facts, the observed-versus-expected outcome) and the
project's configured build commands. Without a reproduction this step cannot run:
report a configuration error rather than bisecting prose.

1. Establish the search bounds: a revision where the scenario did not fail, and
   the revision where it does. If the defect predates the repository's history,
   say so and return `not-determinable` with the earliest revision you can test,
   instead of guessing the boundary.
2. Bisect with the reproduction as the oracle: run the failing test or scenario at
   each mid revision. Use the project's configured build to test a revision — do
   not build a revision with ad-hoc flags — so each result is the same build
   `check-build` would produce. Record the revisions you tested and their outcome
   so a later agent does not repeat them.
3. Read the blamed change against the scenario. Name the line that introduced the
   behaviour the scenario exercises, and attribute it: `introduced` by that change,
   `newly-exposed` by it, or `pre-existing-unrelated` that the change made
   reachable — the attribution a finding record carries.
4. Mark the blamed change defective in the store so §2d attributes its step runs
   and cost to it: this is the record, not a comment. Do not file the defect again;
   the reproduction is already its artifact.

Report a structured result: decision — `blamed` with the change id and its
`introduced`/`newly-exposed`/`pre-existing-unrelated` attribution, or `not-determinable`
with the bounds you reached and why — the revisions bisected and their outcome,
the line that introduced it, and coverage: which revisions you could and could not
build. This is a sensor: `blamed` marks the introducing change; it is never a pass
for the defect itself. The runner-appended retrospective and hand-over blocks follow.
