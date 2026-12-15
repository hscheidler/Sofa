---
schema: 1
id: sofa-ey6b3b3oqd6i3ywh
title: 'File as its own work item, not part of this pull request: confirm history()''s…'
type: chore
created: '2026-12-15T12:00:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:31ebfe7234e5bd4748c5832fc22e3ee665c397259ede18da6c1ef65deed82edf
links:
- type: discovered-from
  target: sofa-630f321bcf4be24ebc96f533fbcd3b5f
attachments: []
---

Independently found by the review of sofa-630f321bcf4be24ebc96f533fbcd3b5f (pull request #195) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py issues loop (history(iid) calls in the master-present branches, unchanged from base a6bf5a8)
scenario: A history log of an id that still has its master file is damaged (unparseable line or non-object row) and reconcile() runs: the base issues-loop branches call self.history(iid) unguarded, so a raise - or a raw non-dict row reaching row indexing - aborts the whole sweep, while the same corruption under the new both-gone branch is contained and reported.
expected: Sweep-wide, the error semantics the change itself establishes in _missing_pair's docstring: a corrupt log is reported instead of raised, so a health sweep never stops at the first damaged file. Today only the new both-files-gone branch meets that standard.
observed: The change adds tested, pinned containment for the new both-files-gone branch but leaves the older history reads for ids with a master unguarded, so the sweep's stated containment principle holds for one reader of the same files and not the other. This is a design-consistency gap in pre-existing code, not caused or widened by this change, so it is filed separately and does not hold this merge.
evidence: Supplied guard mutations quote the base issues-loop branches verbatim: 'if self.history(iid): problems.append(f"missing state for {iid}")' and 'elif not self.history(iid): self._adopt(iid)' - both call self.history(iid) with no try around them, unchanged at head. The new corrupt-log test (green, 1004/1004) proves damaged log content propagates visibly through history() (it surfaces as a caught raise or a raw non-dict row), so in every mechanism consistent with that green run, the same corruption under the base branch is unguarded. history()'s internal parse behavior is not in the supplied material; that is the recorded check.
suggested fix: File as its own work item, not part of this pull request: confirm history()'s failure mode on damaged lines by reading its source or a one-off scratch reproduction, then extend the same fail-closed naming (unreadable history for <id>, sweep continues) to the issues-loop history reads, with a test mirroring tests/ottoman/test_store.py:457-495 for an id that still has a master.
