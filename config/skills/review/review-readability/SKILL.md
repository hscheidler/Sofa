---
name: review-readability
description: Review readability and local organization of an existing or changed bounded code area using concrete comprehension tasks.
---

# Review readability

Review the specified code and enough surrounding context to understand it.
Focus on comprehension, not personal style or formatting alone.
For a change review, compare base and head readability and examine surrounding
code; distinguish change-related problems from pre-existing issues.

1. Follow representative operations and explain their control flow. Identify
   deep nesting, surprising branches, clever tricks, or implicit ordering
   that materially obscure behavior.
2. Check whether names describe roles and domain concepts, related code is
   grouped, and module boundaries and organization make navigation sensible.
3. Examine repeated or near-identical blocks and copy-paste artifacts for
   drift or comprehension cost. Recommend extraction only when it improves
   clarity without hiding meaningful differences.
4. Check whether comments explain non-obvious intent, assumptions, or
   rationale and whether they contradict or merely repeat the code. Consider
   simpler structure or naming before suggesting extra comments.

Prioritize by comprehension and maintenance impact; record `unknown` when the evidence is silent.
Report each material finding with comprehension scenario, precise evidence,
consequence, confidence, and a proportionate improvement. End with code paths
checked and evidence gaps. Do not edit the system unless explicitly requested.
