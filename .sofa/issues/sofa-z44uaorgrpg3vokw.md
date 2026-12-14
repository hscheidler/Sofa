---
schema: 1
id: sofa-z44uaorgrpg3vokw
title: Common-sense review before a question is escalated to a human gate
type: chore
created: '2026-12-13T09:46:08Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Common-sense review before a question is escalated to a human gate

A human gate should be the last resort, not the first. Today a step can open a gate for something a model, the
tracker or the checker can answer, and the operator then becomes the bottleneck — the open-gate count kept
climbing back to 12-15 every few hours. Examples seen:
  - the classify step re-asking a "supply the missing classification evidence" question the operator had
    already answered (and the evidence was already in the tracker);
  - a gate asking whether two tracker ids exist (the tracker can answer that directly);
  - a high-risk approval whose rollback was already verified and reversible.

Add a common-sense review on the gate-raising path, before the gate is opened:
  - the runner (or one cheap checker turn) first tries to answer the question from what it already has: the
    tracker, the recorded operator answers, the revision, the checks, the memory graph;
  - only a question that is a genuine decision the system cannot make — a policy or scope call, a product
    choice, an unverifiable rollback, or a real ambiguity a person must settle — becomes a human gate;
  - a question a model or the tracker can answer is resolved inline and the item proceeds; no gate is opened;
  - when a gate must be opened, it names in one line what only a person can supply.

Acceptance:
  - the classify "supply the missing classification evidence" re-ask does not open a gate when the operator
    already answered, or when the evidence is in the tracker / revision / checks;
  - a gate is opened only for a decision a person must make, and each opened gate states the thing only a person
    can decide;
  - a no-op / duplicate / already-satisfied finding is closed as duplicate/superseded rather than gated.
