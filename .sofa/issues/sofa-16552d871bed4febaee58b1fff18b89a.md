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
- type: validates
  target: sofa-b7c6cc2bd92e7fecc475893a299564b9
- type: validates
  target: sofa-bc51d81606bb7142e50723243da00182
- type: validates
  target: sofa-c21afd6eb36a8d2bceda3ce3732f9c79
- type: validates
  target: sofa-c2296e430630a1e8fd0c32dbd7b338fa
- type: validates
  target: sofa-1db6c40230b7739cf8bce011a8c8ad60
- type: validates
  target: sofa-ab47d637c77d6b10c21934fe534daac7
attachments: []
---

Add `Promoter.reanchor(findings, tree)` in src/sofa/promote.py beside finding_summary (promote.py:183). Per finding: strip `location` with touchpoint_path (implement.py:144), validate with safe_path (implement.py:96), read only inside task worktree, excerpt at head with line_excerpt (implement.py:188), head sha via self.git(tree,'rev-parse','HEAD') (implement.py:569). Additive keys: head_location (`path:start-end` or `path`), head_excerpt, head_sha, anchor_state in {unchanged,moved,missing-file,missing-range,unavailable}. Copy finding, never mutate/drop. Any git/read/validation failure -> unavailable, no filesystem read for absolute/.. /.git. Update finding_summary (promote.py:183-188): emit `severity head_location (was location): fix` only when moved; plain location otherwise; empty -> `review rejected`.
