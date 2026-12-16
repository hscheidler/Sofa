---
schema: 1
id: sofa-4d04db0e56de8508beb0f8b4bd8afafb
title: Route both publication pushes through one explicit-lease Worker helper
type: task
created: '2026-12-15T16:43:38Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4d04db0e56de8508beb0f8b4bd8afafb
links:
- type: discovered-from
  target: sofa-numu4qby5k3t5yvi
- type: validates
  target: sofa-f6a40e8ec36476e77cf3f446a54c709d
- type: validates
  target: sofa-87433d4c6dd63e337b88c51c47514f3b
- type: validates
  target: sofa-ba8e37033da921be907a89133686b419
attachments: []
---

Location: src/sofa/implement.py:1324-1334 and src/sofa/promote.py:698-703. Introduce one Worker push helper (publish_branch style): query `git ls-remote origin refs/heads/<branch>`, push `--force-with-lease=refs/heads/<branch>:<sha>` when present, no lease when absent, and refuse loudly on mismatch. Route push_and_open (keep the -u on first publication) and push_branch through it. Confirm push_and_open's worktree tracking-ref state first — the work tree under work/ was not readable here. Cost: one extra ls-remote round trip per publish; publication is off the hot path.
