---
schema: 1
id: sofa-1dfcffb2a4a2df7e9a38e9a722a21821
title: Record research sandbox TMPDIR and interpreter grant
type: task
created: '2026-12-13T15:27:28Z'
author: sofa
source: null
external_ref: sofa:task:sofa-1dfcffb2a4a2df7e9a38e9a722a21821
links:
- type: parent-child
  target: sofa-wpcuu5jqxpql6ss5
- type: validates
  target: sofa-ac3e9700fd62a8a532f75d44c6ae6003
attachments: []
---

Add paragraph to docs/design/requirements.md §6 Security (around :496-506) or docs/design/process-definition.md: rw per-attempt TMPDIR bind plus ro venv interpreter for research steps, no tmpfs size cap in bwrap 0.12.0 as accepted risk, untrusted repo test code runs inside existing bwrap (unshare-all, no network, cap-drop ALL, prlimit). Update config/process/process.sofa.yaml:315-319 comment to note research checks may now execute python. Docs only, no code.
