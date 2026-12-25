---
schema: 1
id: sofa-aganeuzzvn2altue
title: Return structured, filterable candidate summaries for issue search and dedupe
type: chore
created: '2026-12-24T03:26:06Z'
author: sofa
source: null
external_ref: sofa:retrospective-review:e13e448672317c807d8938a1a5223972
links: []
attachments: []
---

Search and dedupe steps receive long or truncated candidate descriptions and repeatedly scan 80-190 entries by hand to find path, symbol, touchpoint, parent or link overlap. Add structured candidate previews that expose path, symbol, touchpoint, status, parent and link metadata and support filtering or batched summaries, so agents can identify likely duplicates and related issues without reading every description or performing repeated searches. Preserve existing match fields and truncation contracts.

Grouped retrospective memories:
- [551213bc94a52447e54d9998a44efc1cf8147d7b1a80246b73e19354ba3c7489] unknown.cost (5 occurrences): reading
- [05d317be586ce2fbe5e9048091737eb3163f0b5ae506a0c3f44ec167133859e9] unknown.cost (2 occurrences): reading candidate descriptions
- [4ac9daad31df975fe1b4a4d7b0491c6db814268f5212d71c501be5e880028118] unknown.cost (2 occurrences): reading candidates
- [74f296e6d3782e14e2e7f12401d6b24f3580c6bad5b16f861c6aac5330137ae0] unknown.cost (2 occurrences): reading source and candidate descriptions
- [2f519551377f33082579faa3a09caecf9cf427d41f2627cc95abf3ef784ffcf6] unknown.cost (2 occurrences): reading source and searching candidates
- [1715120ee2484467659dc0008c3ab9cc1e44f6b5ecca588832e46b242400a64b] unknown.cost (2 occurrences): search
- [1eb11bfa2763c06a4887cd0cc5f7c8266282be46cc1744155cf9524eecc6c11e] unknown.wanted (2 occurrences): supply parent issue and link graph with candidates.
- [7d02869638c836a6e2a5fdc092034fbc5ef742b50f2912567562d32f4c1fd49a] unknown.cost (1 occurrence): - candidate comparison and source inspection. - minimal grep and sed commands.
- [82962f2e897f8649924f1782f251f172790429cf32f5871971ed0efce002b1fe] unknown.cost (1 occurrence): all effort in reading truncated descriptions and grading touchpoint overlap
- [72a792206b5b503d751564b8e8865b3a19299bd057012ebaf82c7fcc9c898788] unknown.cost (1 occurrence): all effort in scanning 106 descriptions for path and symbol matches
- [7c67e8d178de955d4f8f4cde59d0c9cf358cc9f1eea4eb1779a840361146cd83] unknown.cost (1 occurrence): all effort in scanning 108 descriptions for skill-path overlap
- [cb412be76044b6d39a35481df9c02d95efcc29fdb9904da5fa2a356edeab4d74] unknown.cost (1 occurrence): all effort in scanning 112 descriptions for project.py and digest mentions.
- [86ff787e6a3b9d94440adfedc1de994bbb3e9c7caa0cd8169214cf3d7a78c305] unknown.cost (1 occurrence): all effort in scanning 130 descriptions for touchpoint overlap
- [abb40eef8c68815e443775490ed792a24bb6288acc347fd6e67080ee16365e39] unknown.cost (1 occurrence): all effort in scanning 145 descriptions
- [0fbbc01f965e86d9842cd8f8f78cc3c872bae82c4aecf61497626be136d7311c] unknown.cost (1 occurrence): all effort in scanning 159 descriptions for ottoman-store overlap.
- [d723c5c8f9b4efaec226797ec3b9ad4483ad3775ff1920158e04a270df060f12] unknown.cost (1 occurrence): all effort in scanning 176 candidates for touchpoint overlap
- [40a8026638692afc341bbcbbf0fb863217bbf10f28485d9c6086c5b16c52d235] unknown.cost (1 occurrence): all effort in scanning 180 descriptions for planning.py and guard-record overlap
- [ece77b4a76be0101a46b4de35a3a2385ce0effee9d3b9c87df12e1e3aea7b4f0] unknown.cost (1 occurrence): all effort in scanning 189 candidate descriptions for gateway.py and max_input mentions
- [caf6d6b4461c04f1b014e9dec9c318683d9f6e37276c5d46cb3890c659266fcd] unknown.cost (1 occurrence): all effort in scanning 81 candidate descriptions for the two touchpoint paths.
- [81c0fcd41788c10e40de0a94ff5d4a56f2c9cc43e4ec754119fcd0b38323ecdf] unknown.cost (1 occurrence): all effort in scanning 88 descriptions for diff.py references
- [2dde07992e2f16d91defe8afdb1735f793718abe066cb5e4dc84e0d4e12faf5c] unknown.cost (1 occurrence): all effort in scanning candidate prose

Evidence: The dominant actionable cluster is read-only source inspection: over a hundred cost memories describe spending whole budgets re-reading supplied head files to confirm already-applied diffs and manually deriving line numbers, hunk offsets, unique anchors and exact needles; this extends the existing anchor-index issue rather than creating a duplicate. A second repeated cluster is manual scanning of 80-190 candidate descriptions during search/dedupe, which benefits from structured filterable previews. Negative/no-change entries and contentless fragments were removed as non-actionable.
