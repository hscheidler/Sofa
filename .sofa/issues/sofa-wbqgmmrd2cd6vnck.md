---
schema: 1
id: sofa-wbqgmmrd2cd6vnck
title: 'File as its own item: confirm or supply the producer of…'
type: chore
created: '2026-12-15T07:13:12Z'
author: sofa
source: null
external_ref: sofa:review-finding:d4df565f7d210a013626d32aaa022cf14c92e76d5f499e08593d1c850940d0fd
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: blocks
  target: sofa-vbkbs2l6mels4tsv
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/promote.py file_followup ~:268-273, legacy ref from (finding or {}).get("legacy_signature"); producer side of the review-to-promote finding contract (outside the supplied diff)
scenario: A re-review restates a finding whose signature scheme changed; file_followup probes the legacy triple-digest ref only if the finding record carries legacy_signature; if the review side never emits that field, the legacy half of the probe is unreachable in production and the duplicate-item failure mode the C5 guard exists for re-opens for old-filed findings
expected: The consumer of an optional contract field has an in-repo producer (or a recorded decision that the field is supplied externally), so the legacy probe is live for real findings, not only for hand-crafted test findings
observed: The supplied diff consumes finding["legacy_signature"] tolerantly and the new tests hand-craft it, but no producer of the field appears anywhere in the supplied inputs; degradation on absence is graceful (cause-ref-only probe, old behavior), so no defect is forced in this change
evidence: full supplied diff (only src/sofa/promote.py and tests/sofa/test_promote.py touched); tests construct findings with legacy_signature directly; previous_findings records carry no legacy_signature key
suggested fix: File as its own item: confirm or supply the producer of finding["legacy_signature"] in the review flow (or record that reviewers emit it by contract), then this probe's legacy half is live for production findings
