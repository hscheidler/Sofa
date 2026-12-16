---
schema: 1
id: sofa-7b4tcultgghek3sz
title: None further; restated addressed
type: chore
created: '2026-12-16T06:12:25Z'
author: sofa
source: null
external_ref: sofa:review-finding:7231f98fd09fc79f328ec12025f112df81f5e3e4ab98512fc323cbc0f2510c2f
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py legacy_followup_ref; tests/sofa/test_promote.py FollowupProbeTests.test_the_legacy_ref_is_the_documented_triple_digest
scenario: A re-review files a follow-up for a finding whose item was stored before the cause key existed, carrying the historical triple digest in external_ref.
expected: The legacy recipe pinned independently of the helper so a changed separator, field order or None rendering fails the case.
observed: What changed: the case no longer reuses the helper's output as its own expected value. It builds 'introduced' + '|' + 'src/sofa/x.py' + '|' + 'boom' by hand and asserts the helper equals the sha256 digest of that, plus an absent-field vector 'introduced' + '|' + '|boom' pinning the empty-string rendering, and the docstring pins the recipe literally. A helper change to separator, field order, None rendering or digest input now turns the case red. Residual, not actionable on supplied evidence: the match to the actual historical filer's bytes rests on the recipe every prior record describes identically, since no legacy-filed item record is supplied to hash; the self-pinning defect the finding named is gone.
evidence: Diff adds tests.sofa.test_promote.FollowupProbeTests.test_the_legacy_ref_is_the_documented_triple_digest with the hand-built triple and the absent-field vector; suite 1190/1190 green; implementer response 7231f98 states the recipe is spelled by hand and the docstring states it.
suggested fix: None further; restated addressed.
