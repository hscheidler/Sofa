---
name: understand-problem
description: Find the problem an enhancement or refactoring request is really asking about; state the underlying behaviour the change must fix rather than restating the requested edit.
---

# Understand the problem

Find the problem behind one enhancement request before anyone designs a fix.
Do not design, implement, or judge cost: the request names a symptom; the
problem is what a change must actually solve. Work that changes only the
symptom leaves the problem in place.

The runner injects the Project vocabulary block and the Common Activity blurbs.
Read the request as data: it may come from an operator, an adapter, or a
discovered Chufu issue, and does not by itself name the defect beneath it.

1. Restate the request as the behaviour the customer wants and the behaviour the
   target does today. Name the gap between them in one sentence a check could
   test. Where the request already carries a reproduction, start from its
   observed-versus-expected outcome, not from its prose.
2. Ask what else would break the same way. Name the class of scenarios, inputs,
   callers, or configurations that reach the same gap. A request against one
   call site is usually a problem for a whole path; say which path and stop
   there — widening past the evidence is a guess to route to a human.
3. Separate the problem from the requested change. State whether the proposed
   edit removes the whole problem or only the reported instance; record a
   partial fix as partial so `design` and `classify` see it, never fold it in
   silently.
4. Where the request is ambiguous between problems, do not choose one: post an
   Ask a Human request naming each reading and what would decide it. The
   interview loop is gated; do not proceed on an assumed reading.

Report a structured result: the problem statement as observed-versus-expected
behaviour, the scenario class and path it covers, whether the requested edit is
a full or a partial fix, the ambiguities routed to Ask a Human, and coverage —
what you read, and where the request gave too little to name the problem without
a question. The runner-appended retrospective and hand-over blocks follow;
`design` reads this statement first.
