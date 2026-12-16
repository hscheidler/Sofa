---
schema: 1
id: sofa-aqbi2vqwqaqvsdn5
title: 'Own work item, not this PR: first run the recorded check — read _split_master…'
type: chore
created: '2026-12-15T10:49:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:927cba643b7191b28e3710cc98a94e9d8a30915071ca99dec1b6470317d4cd6a
links:
- type: discovered-from
  target: sofa-d4433eb7a7dbc72e1dd1fee9d242cce5
- type: blocks
  target: sofa-ighmdu5qu7wo3kta
attachments: []
---

Independently found by the review of sofa-d4433eb7a7dbc72e1dd1fee9d242cce5 (pull request #190) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py _split_master parser and its bulk readers (memory search/scan paths; reconcile() joins them in head at the new scan, ~store.py:510-520)
scenario: An operator hand-edits or externally corrupts a memory note so its front matter is malformed, or its links value is not a list; any command that runs a bulk memory scan (reconcile() after this change) processes that note.
expected: A uniform, module-level policy for corrupt note data in bulk readers: either every bulk reader reports the bad note as a problem and continues, or every reader fails fast the same way; the integrity report is not silently partial.
observed: Established convention on main is parse-or-raise from the shared parser, so any malformed note already breaks existing readers; the task mandated reusing that parser, so reconcile() now propagates the same raise behavior, and its new scan additionally skips a non-list links value silently (isinstance check continues with no problem reported). This reach extension is inherent to the mandated reuse; the policy gap itself predates the change.
evidence: Diff head a044a633: the scan calls _split_master with no handling and `continue`s on non-list links; verification record states malformed front matter raises IssueError from _split_master (reported, not confirmed in this review); baseline behavior of memory readers already routes through the same parser.
suggested fix: Own work item, not this PR: first run the recorded check — read _split_master and the bulk readers (memory search and the new reconcile scan) to confirm the exact malformed-input behavior — then define one corrupt-note policy for all bulk readers (catch-and-report per note, or fail fast everywhere) and pin it with a test. Do not add a divergent catch inside reconcile() alone.
