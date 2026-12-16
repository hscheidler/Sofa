---
schema: 1
id: sofa-5af2bed60f72af9ba33f9ab9333df227
title: Pin push_and_open lease argv with fake git
type: task
created: '2026-12-15T17:07:19Z'
author: sofa
source: null
external_ref: sofa:task:sofa-5af2bed60f72af9ba33f9ab9333df227
links:
- type: parent-child
  target: sofa-numu4qby5k3t5yvi
- type: validates
  target: sofa-7d563302439b07f98fd34820ac0fec9d
- type: blocks
  target: sofa-af3d241a0db26f289860150d62e19542
attachments: []
---

Add a Worker.push_and_open argv test to tests/sofa/test_implement.py using worker() (tests/sofa/test_implement.py:32); a recording fake replaces w.git (pattern: tests/sofa/test_implement.py:767) that answers the ls-remote call with a 40-char sha or with '' and records every argv. Assert: ls-remote queried for refs/heads/<branch>; push argv carries --force-with-lease=refs/heads/<branch>:<that sha>; with empty ls-remote no --force-with-lease appears; `-u origin <branch>` still present. Drive it through prepare_review-shaped metadata (impl.branch) or directly with a dict m. Stub remote()/forge_token() to return falsy so the forge path exits early on info['note'] (src/sofa/implement.py:1334-1337). Invariant after: new test green, full suite green, no edit to the protected guard file.
