---
schema: 1
id: sofa-qr4wly2ib2sjzw63
title: Design and implement a Sofa operations dashboard
type: chore
created: '2026-12-12T01:00:13Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-gfyoflfgqsn7dkbn
attachments: []
---

Sofa has no UI; operators read `sofa status`, `sofa report` JSON, step transcripts and the ledger by hand.

Design, then implement, a read-only local dashboard showing: the backlog by queue and step; active steps with links to their transcripts; the ledger (spend, retries, failures); and recent reports.

Constraints: read-only over the tracker and the ledger (no writes into the store); local only; no new secrets or network endpoints; works with the git-plain-files store.

Deliver the design (what it reads, how it is served) first, then the implementation with tests. Acceptance: a written design plus a `sofa dashboard` entry point backed by the existing read paths (`report.build`, `status`).
