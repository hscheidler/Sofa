---
schema: 1
id: sofa-wpcuu5jqxpql6ss5
title: Pre-provision a writable TMPDIR and the project interpreter in the research
  sandbox
type: chore
created: '2026-12-13T09:49:52Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-trdt4ubcnjsexv6w
attachments: []
---

# Pre-provision a writable TMPDIR and the project interpreter in the research sandbox

Reproduce/bisect/verify turns cannot run anything, so they fall back to static reasoning: the sandbox has no
`/tmp`, no runnable project venv, and sometimes no shell.

Retro evidence: "/tmp directory nonexistent; inline reads substituted for file diffs" · "Pre-created TMPDIR
writable in the sandbox so tests can run" · "pre-provisioned project venv usable as `python` in /source so
acceptance tests can be written, run and recorded red/green" · "Run access for configured commands. Would turn
proof claims into measurements." · "No shell. Mutation proofs not executed."

Fix: give the read-only research sandbox a writable TMPDIR and a runnable interpreter for the project's checks
(`python` on PYTHONPATH=src). Acceptance: a reproduce/bisect step can run `python -m unittest …` and the
configured checks, and record the executed output.
