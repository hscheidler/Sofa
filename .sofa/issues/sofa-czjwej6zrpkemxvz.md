---
schema: 1
id: sofa-czjwej6zrpkemxvz
title: File a separate diagnostic work item (evidence-needed, not a speculative…
type: chore
created: '2026-12-16T08:30:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:de046558927ebcd8d2e4b1ee92a777c7b9a883563c52f253e6280c4fd4001625
links:
- type: discovered-from
  target: sofa-390a1de79aaf2434f891b2afa41197f0
attachments: []
---

Independently found by the review of sofa-390a1de79aaf2434f891b2afa41197f0 (pull request #266) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/gateway.py:294-306 (BYTES_PER_TOKEN_FLOOR = 3 and token_estimate docstring claim '3 is the floor for code/JSON')
scenario: A provider on a served route tokenizes a research payload denser than 3 bytes per token (punctuation-heavy JSON/code can approach 2-3); the provider call succeeds but its reported prompt_tokens exceeds the booked token_estimate(bound), so settlement refuses a request the gateway already admitted and the run's spend is wasted into the retry path.
expected: The booked maximum bounds every provider-reported prompt_tokens for requests the gateway admits, per the head comment 'token_estimate is a ceiling, so a provider's reported prompt_tokens for this request fits the booked maximum'.
observed: The claim rests on 3 being a true bytes-per-token floor for the ASCII/JSON these prompts carry. It is a static assertion: no measurement of any served route's actual tokenization density is supplied. Enforcement itself is proven live (planning_conformance fixture: hard-coded 91 input tokens was refused for a small prompt), so if the floor is ever breached the refusal fires on a completed, paid-for call. At base this refusal was unreachable because raw bytes were booked; the tighter, contract-correct bound makes the band reachable. No occurrence is evidenced and the pinned c2 equality (booked == token_estimate(raw)) intentionally forbids ad-hoc headroom, so any remedy belongs in a measurement-backed follow-up, not in this PR.
evidence: src/sofa/gateway.py head comment claiming the ceiling property; tests/sofa/planning_conformance.py:41-45 comment documenting settlement refusal on usage above the booked bound (runtime evidence the enforcement is active); guard proof for c2 showing booking is exactly token_estimate(bound). Gap: no tokenizer measurement for the routes in the model catalog; diwan settlement source not supplied.
suggested fix: File a separate diagnostic work item (evidence-needed, not a speculative rating): measure actual bytes-per-token of provider-reported prompt_tokens against the gateway's serialized bound on real research payloads for each served route; if any route can dip below the 3-byte floor, a follow-up change should add measured headroom at the token_estimate seam or relax the input-token settlement refusal, updating the c2 pin in the same change.
