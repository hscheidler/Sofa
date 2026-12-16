---
schema: 1
id: sofa-mzbhyjvbvjvakaky
title: File an item to add a contract test pinning the impl.merge_conflict key set…
type: chore
created: '2026-12-15T07:47:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:7a5d3d442d6526e254c3e50e0d2bb6182b401632d285d4d80ce0a4e2a5b59aaf
links:
- type: discovered-from
  target: sofa-7fb467e13e1475e5fb7e8984e4f37039
attachments: []
---

Independently found by the review of sofa-7fb467e13e1475e5fb7e8984e4f37039 (pull request #146) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py integrate_main conflict branch (not in the supplied diff; existence inferred from MergeConflictTests fixtures at base and the design promise that integrate_main writes the same record keys)
scenario: Two writers of impl.merge_conflict (the integrate-main path's existing writer and the new conflict_cursor) must stay shape- and semantics-compatible; if they drift (e.g., one stops writing theirs, or round units diverge), the resolver turn consumes whichever writer ran last.
expected: One writer, or a pinned contract test asserting the exact key set both writers emit.
observed: The contract is pinned only by the resolver-turn fixtures' behavior in the suite, not by a direct test of the record's key set, and the base..head diff shows no integrate_main hunk, so the docstring's 'shared by the integration path' could not be confirmed as a literal shared call site.
evidence: Diff hunks: conflict_cursor added after merge(); no hunk touches integrate_main; implementer design promise 'conflict_cursor writes paths/base/ours/theirs/round — same keys the integrate_main path wrote'; resolve-turn tests green in the 770/770 run.
suggested fix: File an item to add a contract test pinning the impl.merge_conflict key set written by both the integrate-main path and conflict_cursor, or extract the integrate-main write into conflict_cursor so there is one writer.
