---
schema: 1
id: sofa-qhltwxwbnkh5zwey
title: Dedupe review findings by problem, not by signature, when they are filed
type: chore
created: '2026-12-13T09:49:52Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Dedupe review findings by problem, not by signature, when they are filed

One underlying defect gets filed under many near-duplicate signatures, so closing it forces a per-signature
re-check of a single fix.

Retro evidence: "The previous round reported one docstring/binding defect under six separate signatures, so
this round had to re-verify and restate six records for one fixed thing; deduplicating by signature at filing
time would have saved…" · "Prior rounds left three signatures for one defect, so the dedupe-by-signature rule
forces three addressed records this round" · "A runner-side dedup or merge of repeated signatures between review
rounds, so a reviewer restates one record per defect instead of six."

Fix: when a review round files findings, merge signatures that describe the same location+cause into one; a
re-stated finding keeps one signature. Acceptance: a single defect yields one open finding across rounds.
