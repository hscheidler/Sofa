---
schema: 1
id: sofa-sqrhs4zoeobqpfab
title: Execute each executable done-criterion check command so verify-done can verify
  it
type: chore
created: '2026-12-13T12:46:47Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Execute each executable done-criterion's own check command, so verify-done can verify it

Plan `define-done` writes executable criteria whose `check` is a shell command, but the runner only executes the
project's configured checks (lint / types / unit-tests) and the guard-proof mutations. So a criterion whose check
is a different command is **unverifiable**, and verify-done fails the round.

Observed (three items parked this way in one hour):
- `sofa-ae440a0050c…` **C1** — `check: cd /source && git status --porcelain -- .sofa | wc -l; git log -1
  --format=%ct -- .sofa/memory .sofa/issues .sofa/history`, `artifact: command: git status --porcelain .sofa`.
  Park: *"Runner executed no C1 command. Recorded checks: lint, types, unit-tests only. Guard proofs cover
  C2–C5, not C1."*
- `sofa-f16bd2a539d…` **D8** — *"runner executed no git comm…"*.
- `sofa-d5bda8ca…` **C9** — a run at a named base revision the runner never uses (related; the runner should
  supply its recorded baseline).

The retrospectives ask for exactly this too: *"Runner hook executing each criterion's own bound command next to
the guard proofs"*, *"Runner-supplied output for each criterion's bound command"*, *"runner executing each
criterion's own bound command (the c0 grep)"*.

Fix: for each executable done-criterion, the runner executes its `check` command in the revision-bound sandbox
(alongside the configured checks and the guard proofs) and records the command, exit status and output. verify-done
then judges the criterion against the executed evidence instead of calling it unverifiable. A criterion whose
command cannot be run (a non-executable description, or a revision the runner cannot stand up) reports that
plainly rather than silently failing the round.

Acceptance:
- A criterion whose `check` is a shell command is executed by the runner, and its result reaches verify-done's
  evidence.
- "Runner executed no <criterion> command" no longer occurs for an executable criterion with a runnable command.
- The unverifiable verdict is reserved for a check whose evidence the runner genuinely cannot produce, and names
  what is missing.
