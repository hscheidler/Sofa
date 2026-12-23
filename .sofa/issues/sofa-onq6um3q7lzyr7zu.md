---
schema: 1
id: sofa-onq6um3q7lzyr7zu
title: Make differential guard proofs the sole default and remove leftover preimage
  burden
type: chore
created: '2026-12-17T07:55:42Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Retrospective evidence (last 24h): guard/preimage/mutation overhead is the largest recurring friction category; over half of retrospectives mention it. Even with differential proofs default, recent turns still report exact-preimage transcription, stale-old rejections, single-hunk mutation limits, guards staying green on revert because their declared mutation/proof target is weak, and prose prompting models to supply mutations.

Change: audit the guard declaration contract, prompts/skills and repair loop to make deterministic differential proofs the sole default input. Stop soliciting textual {path,old,new} mutations from the protect-tests model unless a fallback is explicitly requested; keep accepting legacy mutation fields only as an optional fast path. Improve proof diagnostics to distinguish "guard stayed green on revert" from "guard test itself is broken", and ensure weak proofs route to a concise repair action rather than preimage transcription.

Acceptance: new protection turns declare criterion, path, case and wrong_change without needing a textual mutation; differential proof runs for every guard; legacy mutation declarations still work as fast path; stale/wrong preimage messages disappear from new restore/revert loops; tests cover mutation-free declaration, weak-differential routing and legacy mutation compatibility.
