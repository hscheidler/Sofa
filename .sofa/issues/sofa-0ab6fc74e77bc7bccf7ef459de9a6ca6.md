---
schema: 1
id: sofa-0ab6fc74e77bc7bccf7ef459de9a6ca6
title: Emit WARNING when resolve skips an unreadable or unparseable citation
type: task
created: '2026-12-15T19:08:52Z'
author: sofa
source: null
external_ref: sofa:task:sofa-0ab6fc74e77bc7bccf7ef459de9a6ca6
links:
- type: discovered-from
  target: sofa-eelkdloqtiwj2ygp
attachments: []
---

Location: src/sofa/citations.py:116-118, :136-141, :150-152.
Mechanism: logging where state is still meaningful — emit one WARNING per skipped citation with snapshot-relative path, token text, and a reason enum (read-failed, parse-failed, split-failed). Keep resolve's never-raise promise; log and return as today.
Would have shown: the next occurrence names which cited path could not be checked and why, instead of an unexplained accept.
Cost: one logger.warning per skipped token only; no cost on the verified path, no extra I/O. Modest noise risk if a tree contains many unreadable files, so log once per token, not per scan.
Pairs with the strict-mode task; either alone leaves a residue (silent accept or silent refusal).
