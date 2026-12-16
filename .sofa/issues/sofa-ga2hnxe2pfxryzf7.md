---
schema: 1
id: sofa-ga2hnxe2pfxryzf7
title: In the loop, skip rows whose external_ref is not a string before the membership…
type: chore
created: '2026-12-16T06:13:27Z'
author: sofa
source: null
external_ref: sofa:review-finding:92fbde5479a47276303a310b00e9a432dbbc36dabc4f895b0e141228a31dbf21
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: blocks
  target: sofa-navbyeet4gna2v6m
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py find_followup, the row loop (head 0b3ba115, diff hunk +338..+345)
scenario: A tracker row is a dict with an id but carries a list- or dict-valued external_ref (a foreign or corrupt record; the code already anticipates non-dict rows and missing ids, so malformed rows are in its threat model). file_followup calls find_followup; the membership test `r.get("external_ref") in refs` hashes the unhashable value and raises TypeError, aborting the review step instead of returning a match or None.
expected: Per the comment's own promise, a malformed row is skipped and the caller gets a match or None for any row shape; a row whose external_ref is not a string should be skipped like a row without an id.
observed: The rewritten loop defends the two shapes it names (non-dict rows, rows without an id) but a dict row with a truthy id and an unhashable external_ref (a list or dict) raises TypeError at the set-membership test instead of being skipped, aborting the whole review step rather than filing the finding. The base comparison `== ref` never raised on such a row, so the change narrows the tolerated row shapes while its comment claims the caller only ever expects a match or None. Contrast: None and missing refs are already handled (None is hashable and the falsy filter drops it, pinned by test_a_blank_finding_has_no_legacy_ref_and_never_matches).
evidence: Diff hunk for find_followup in src/sofa/promote.py: `if not isinstance(r, dict) or not r.get("id"): continue` followed by `if r.get("external_ref") in refs:` where refs is a set built from the ref arguments; base line `if r.get("external_ref") == ref:` in the same hunk. Python semantics: `x in <set>` hashes x and raises TypeError for list/dict/set values. Static read of head 0b3ba115; no executed case feeds an unhashable external_ref (FollowupProbeTests rows carry string refs, None, or omit the key), so the suite cannot contradict this.
suggested fix: In the loop, skip rows whose external_ref is not a string before the membership test (e.g. `er = r.get("external_ref")` then `if not isinstance(er, str): continue`), keeping the existing legacy-match log untouched; add one FollowupProbeTests case with a dict row carrying an id and a list-valued external_ref asserting find_followup still returns the string-ref match or None instead of raising.
