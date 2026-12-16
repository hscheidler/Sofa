---
schema: 1
id: sofa-tl27nwrnv7kphjix
title: Re-review diffs base to head across every round, so the per-round delta has
  to be guessed
type: chore
created: '2026-12-15T00:01:05Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-r2525yq7wzduz6rl
attachments: []
---

# Re-review diffs base->head across every round, so the per-round delta has to be guessed

## Observed

`kx7qqmhy` (adversarial-review, a 57-record finding ledger): "the supplied diff is base->head across all rounds
while previous_findings describe two intermediate heads — per-round deltas had to be inferred from prior
findings' observed text; the same two defects were re-filed under many signatures (16 restatements of one
defect, 8 of another)."

`pyelfc40`: "round identities: guard evidence cites head 41b053f while the task head is c9ddf7f ... mixes
prior-round and current-round proofs without labeling which head each executed against."

Reviewers therefore cannot cheaply see what the implementer changed to resolve the previous round's findings;
they re-read the whole cumulative diff and re-judge old hunks, which feeds the restatement bloat and the
10-minute timeouts on 366k prompts.

## Expected

A rework round's reviewer context shows the delta from the head the previous review judged to the current head
with the findings it is answering, while the full base->head diff remains available as background. Guard
proofs and prior findings are labeled with the head they were produced at.

## Acceptance

- A review round after a rework supplies both: the cumulative base->head diff and the previous-reviewed-head..current-head delta
  (with the previous head it is computed from).
- Each prior finding and guard proof carries the head it was recorded against; evidence from another head is
  not presented as this round's.
- A fixture rework's review context names the prior reviewed head and excludes hunks unchanged since then from
  the "delta" block.
