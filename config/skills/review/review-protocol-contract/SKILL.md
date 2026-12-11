---
name: review-protocol-contract
description: Review an existing or changed protocol's message semantics, state transitions, guarantees, and compatibility across participants.
---

# Review protocol contract

Review both sides of the specified protocol, including relevant persisted
state and version combinations. Focus on agreement about meaning.
For a change review, compare base and head contracts and mixed versions,
including affected participants beyond the diff. Distinguish introduced or
exposed defects from pre-existing or unverified issues.

1. Identify participants, message meanings, allowed sequences, state
   transitions, and trust boundaries. Compare specifications, producers,
   consumers, and relevant tests.
2. Check behavior for malformed, missing, duplicated, delayed, reordered,
   unknown, and oversized messages as relevant to the transport and contract.
3. Establish actual ordering, delivery, consistency, and durability
   guarantees. Identify mismatches between what a participant assumes and
   what its peer or transport provides.
4. Examine compatibility during rolling upgrades, including old and new
   participants and unknown fields or versions. Check authentication,
   authorization, confidentiality, replay protection, and resource limits
   where applicable.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with message or sequence, expected and observed behavior,
precise evidence from both sides when available, consequence, confidence, and
a fix or next investigation. End with participants and versions checked and
evidence gaps. Do not edit the system unless explicitly requested.
