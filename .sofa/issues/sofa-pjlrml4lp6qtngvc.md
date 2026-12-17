---
schema: 1
id: sofa-pjlrml4lp6qtngvc
title: 'Own work item: scope the reproduce count to non-closed entries (or have the…'
type: chore
created: '2026-12-15T10:12:25Z'
author: sofa
source: null
external_ref: sofa:review-finding:cfbd56e763c329e3a340b382388cbdb882e7dfc2f0f81d66d49ee434f2cffc93
links:
- type: discovered-from
  target: sofa-10cd9b95cdd7abd8e40a27132dd224bf
attachments: []
---

Independently found by the review of sofa-10cd9b95cdd7abd8e40a27132dd224bf (pull request #162) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py:388 (build, reproduce=sum(...) over entries in the internal dict)
scenario: An entry is closed (superseded, not reproducible, dedupe close) while metadata still carries next_step=reproduce; the report counts it in the reproduce queue even though the change now establishes that closed items are finished work for the sibling counts (human_gate, parked, queued, failed_work).
expected: The same closed-items-are-finished invariant the change applies to human_gate/parked/queued/failed_work covers the reproduce count: closed entries with stale next_step are excluded.
observed: The reproduce line still counts all entries regardless of status; the change fixed its three sibling counts in the same dict but left this one reading unfiltered entries. The change's own new test proves closes leave stale next_step metadata behind (it uses next_step=parked; whether a close can leave next_step=reproduce is not directly evidenced — the scenario rests on the same persist-through-close mechanism, so this is filed, not blocking).
evidence: Read of the diff: the reproduce line is unchanged context, while human_gate moves from issues to waiting two lines above; new test test_a_closed_item_with_stale_parked_metadata_is_not_waiting_or_failed_work evidences stale metadata on closed items but covers parked, not reproduce. No close-path source was supplied.
suggested fix: Own work item: scope the reproduce count to non-closed entries (or have the close path clear next_step) and extend the new closed-stale-metadata test with a next_step=reproduce fixture to pin it. New this round — divergence: this signature was not in the previous round's set; it is pre-existing, not caused by this change, and must not hold this pull request.
