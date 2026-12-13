---
schema: 1
id: sofa-7eujmtjv5n4wifvz
title: Reconcile the installer bd/dolt links with the ottoman replacement
type: chore
created: '2026-12-12T01:00:15Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-amoohaulzvl3gdxw
- type: blocks
  target: sofa-clmbfs7zvcfv4n56
- type: blocks
  target: sofa-vzjlfqs7ncddxnd2
- type: blocks
  target: sofa-y6zzgmtyriut45lq
attachments: []
---

Orphaned branch `sofa/task-sofa-9321de6d8439f664129a7b3d96da679d` (commits ahead of `main`, no tracker record).

Branch subject: "Create bd/dolt symlinks during install".

Reconstructed intent: link the newest vendored `bd`/`dolt` into `prefix/bin`. Beads/Dolt were removed in the ottoman replacement, so the actionable part is the opposite: `install.py::link_tools` still links `bd`/`dolt` and should be deleted.

Verify against the current `main` before implementing; the branch may already be superseded (parts of this work landed during the ottoman/test-pass changes). Reuse or close the issue after that check.
