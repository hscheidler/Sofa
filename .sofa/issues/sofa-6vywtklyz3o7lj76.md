---
schema: 1
id: sofa-6vywtklyz3o7lj76
title: Design the operations dashboard
type: chore
created: '2026-12-12T21:21:51Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-il3j4ptlwewem3xy
- type: duplicates
  target: sofa-qr4wly2ib2sjzw63
attachments: []
---

Sofa has no UI; operators read `sofa status`, `sofa report` JSON, step transcripts and the ledger by hand. We want a real tool — a dashboard an operator can inspect and act from. The authority for what it must do is `docs/design/requirements.md` §3 (Reporting and Dashboard) and §3a–§3e. If the requirement is incomplete, contradictory or wrong, the design corrects it and records why.

`docs/design/dashboard-design.md` is a rejected draft (PR #60): it reduced the tool to a read-only viewer and declared it "never a control surface", which contradicts §3c. Replace it.

Replace the dashboard-design.md.
