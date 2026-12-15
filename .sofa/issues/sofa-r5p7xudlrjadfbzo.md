---
schema: 1
id: sofa-r5p7xudlrjadfbzo
title: Key implementer responses to the exact review-finding signature
type: chore
created: '2026-12-13T09:49:52Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Key implementer responses to the exact review-finding signature

In a rework, `impl["review_responses"]` is keyed by values that do not equal a finding signature, so every
reviewer re-cross-references them by hand.

Retro evidence: "An implementer-response key that matches its finding signature exactly (the response for
8d1b37d58… is keyed 8d1b37d59…, one hex off)" · "Implementer responses keyed by the exact finding signature
they answer, and one fold-path test in the protection set" · "implementer_responses are keyed by content hashes
that must be cross-referenced to previous_findings signatures by hand".

Fix: the runner refuses a `resolved` map whose keys are not exactly the open finding signatures (or names the
unmatched keys in the corrective). Acceptance: every response key equals a finding signature, or the rework is
re-asked.
