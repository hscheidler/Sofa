---
schema: 1
id: sofa-6soail7ayfjkvuuh
title: Execute each guard mutation proof in the runner, not by static reasoning
type: chore
created: '2026-12-12T21:27:40Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-ei7i73ef3vlcqk2h
attachments: []
---

Observed

protect-tests runs on the verifier with no shell, so it can only reason about whether a guard test would
fail under a mutation. The requested proof is a runner-executed one. Verbatim asks from the last 16 hours of
step retrospectives (all z-ai/glm-5.3-flash):

- "no command execution surface. Mutations and new cases unrunnable here."
- "wanted: scratch-tree hook: apply mutation, run unittest, revert, report."
- "wanted: a runner hook that replays a guard's recorded {old,new} mutation automatically at the first
  post-implement check run."
- "wanted: runner-executed mutation proof per guard case ... would prove each mutation by execution, not trace."

Where a proof does exist it covers only some cases: verify-done retrospectives report "No executed mutation
proof for c1 guard" and "guard_proofs records an executed mutation result only for the C2 case".

Expected

The runner applies each guard's declared {path, old, new} mutation to a scratch tree, runs the pinned unit
command, reverts, and records pass/fail per guard case in guard_proofs. protect-tests then reports an executed
proof, or names the case whose mutation it could not run, instead of asserting the proof statically. check-build
already runs the project unit command, so the execution channel exists.

Gap

A vacuous guard (a mutation that does not actually break its assertion) is accepted when the proof is static.
The proof is missing only because the protect-tests step has no execution surface, not because it is hard.
