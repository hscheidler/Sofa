---
schema: 1
id: sofa-emoucutn4i3cjtfa
title: 'File as its own maintenance item, not part of this PR: extract a single…'
type: chore
created: '2026-12-14T09:27:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:4da5c4748c14937f33948dc880c72c5523f072cb885575c076399765c40c9a20
links:
- type: discovered-from
  target: sofa-c26bef31259b7385b3996cc85b68ed20
attachments: []
---

Independently found by the review of sofa-c26bef31259b7385b3996cc85b68ed20 (pull request #137) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py:59-86 (search validation, head revision 5c363ada); pattern pre-existing at base 5ff0ef4a with three identical raises
scenario: A maintainer adds or edits one validation clause (next argument) and copies the raise; a later edit changes one message but not the others, so callers and any test keying the exact refusal string see inconsistent messages.
expected: One shared refusal construction so the pinned message cannot drift between guard clauses.
observed: Seven separate raise Refused('invalid search_issues arguments') statements, one per clause; the base already repeated it three times and this change adds four more following the same pre-existing pattern rather than introducing a new structure.
evidence: Diff base 5ff0ef4a..head 5c363ada: base search() holds three identical Refused raises (whole-args chain, path, labels); head holds seven (args, query, path, labels, closed, closed_within_seconds, empty-query-no-filter). Read directly from the supplied diff.
suggested fix: File as its own maintenance item, not part of this PR: extract a single module-level refusal helper (e.g. _refuse() raising the pinned Refused) or reference one message constant from every clause in src/sofa/research.py, so drift of the refusal string is impossible.
