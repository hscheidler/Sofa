---
schema: 1
id: sofa-f01cc7fc3bf0086fce8c0b9fbe0c6730
title: Record worktree quarantine and recreate as a store history event
type: task
created: '2026-12-15T03:11:25Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f01cc7fc3bf0086fce8c0b9fbe0c6730
links:
- type: discovered-from
  target: sofa-h76tcd3uaq23fte3
- type: grouped-into
  target: sofa-145358fcffe99b8717327000df037784
attachments: []
---

Location: src/sofa/implement.py:519-535 ensure_worktree, src/ottoman/store.py:129-134 _write, :164-190 update.
Record the quarantine/recreate as a store history event (quarantine path, branch, base) instead of only an impl metadata update. Extend the event payload if update() cannot carry it. Append-only, one JSON line.
Cost: one extra store write per recovery (rare), none on the normal creation path.
