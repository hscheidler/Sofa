---
schema: 1
id: sofa-acb4d19b08ad1db5c19a2fdb2735db83
title: Guard WorkerGit.git against zero arguments
type: task
created: '2026-12-15T12:19:43Z'
author: sofa
source: null
external_ref: sofa:task:sofa-acb4d19b08ad1db5c19a2fdb2735db83
links:
- type: parent-child
  target: sofa-nqnxb2doox5y5uwq
- type: validates
  target: sofa-150b7c6d3734d9cf3ee516190547e5b1
attachments: []
---

In src/sofa/implement.py, WorkerGit.git (:605-611) guard zero subcommands: call planning.need(args, ...) before subprocess.run (:606) so an empty tuple raises Refused instead of reaching args[0] in the refusal format (:610). Message names the missing subcommand. Signature and behaviour for >=1 arg unchanged; tests/sofa/test_implement.py:250 caller unaffected. Invariant after change: no git process spawned and Refused raised for zero args; existing suite green.
