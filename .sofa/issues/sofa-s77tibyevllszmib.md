---
schema: 1
id: sofa-s77tibyevllszmib
title: 'File a separate verification item (never part of this pull request): regenerate…'
type: chore
created: '2026-12-15T08:12:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:71f588a1e6258157b9fed17122dfef0786ffa1076b02cd180597fb7d301bd208
links:
- type: discovered-from
  target: sofa-112901b66562da0b462d090b35ede898
attachments: []
---

Independently found by the review of sofa-112901b66562da0b462d090b35ede898 (pull request #177) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_research_refusal.py SearchRefusalContractGuard (3 cases); mutation records target src/sofa/research.py raise literals
scenario: Verify harness replays each refusal guard's mutation to prove sensor quality; the three mutations were authored against base text raise Refused("invalid search_issues arguments") inside each clause, which head c941897 no longer contains because this change replaced it with Refused(_SEARCH_ARGS).
expected: Each of the three refusal guards carries an executed mutation proof at head: drifting the refusal message (now the _SEARCH_ARGS value at src/sofa/research.py:19) makes the guard fail.
observed: All three replays were rejected stale-old (mutation old-text absent at head), so sensor quality for the three refusal pins is execution-unproven; it is established by static reasoning instead: assertEqual(str(caught.exception), MESSAGE) fails on any message drift, all 7 raise sites share the single constant (C4 count), and the guards pass green in the 824/824 suite. The fourth guard (envelope) has an executed proof=pass.
evidence: guard_proofs: 3 entries proof=rejected reason=stale-old (non-bool then_answer, blank path, blank label); guards[].evidence static traces on base 8fc28024; executed suite 824/824 at head includes all four guard cases; head src/sofa/research.py:19 holds the exact string; envelope-guard mutation ("truncated"→"cut") proof=pass.
suggested fix: File a separate verification item (never part of this pull request): regenerate the three refusal mutations against head — mutate the _SEARCH_ARGS value at src/sofa/research.py:19 to a drifted string instead of the removed literals — and replay them in a writable workspace; expect each SearchRefusalContractGuard case to fail under its mutation. This mirrors the prior step's own remaining plan (replay 3 stale guard proofs at head).
