---
schema: 1
id: sofa-16552d871bed4febaee58b1fff18b89a
title: Add reanchor helper and head-aware finding summary
type: task
created: '2026-12-13T15:30:42Z'
author: sofa
source: null
external_ref: sofa:task:sofa-16552d871bed4febaee58b1fff18b89a
links:
- type: parent-child
  target: sofa-zf22fou3j2acqw6h
attachments: []
---

Add `Promoter.reanchor(findings, tree)` in src/sofa/promote.py beside finding_summary (promote.py:183). Per finding: strip `location` with touchpoint_path (implement.py:144), validate with safe_path (implement.py:96), read only inside task worktree, excerpt at head with line_excerpt (implement.py:188), head sha via self.git(tree,'rev-parse','HEAD') (implement.py:569). Additive keys: head_location (`path:start-end` or `path`), head_excerpt, head_sha, anchor_state in {unchanged,moved,missing-file,missing-range,unavailable}. Copy finding, never mutate/drop. Any git/read/validation failure -> unavailable, no filesystem read for absolute/.. /.git. Update finding_summary (promote.py:183-188): emit `severity head_location (was location): fix` only when moved; plain location otherwise; empty -> `review rejected`.
