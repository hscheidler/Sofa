---
schema: 1
id: sofa-jhdp6rh6c6gxogfr
title: Stale comment references a non-existent method in Ledger.__init__
type: chore
created: '2026-12-24T06:25:45Z'
author: sofa
source: null
external_ref: sofa:quality-review:39077ee7e5caa0c10a7fb50f057ddf97
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component ledger · component level
Location: src/diwan/__init__.py:Ledger.__init__ (self.local comment)
Observed: A stale cross-reference in the comment guarding the thread-local connection cache.
Expected: Comments reference the actual member names and explain the lifecycle constraint (self.local.db lives between first connection() and close()/__del__).
Evidence: Comment text `(see _connection/transaction)`; the class defines Ledger.connection and Ledger.transaction, and `_connection` does not appear in the supplied file.
Suggested change: Reword to reference Ledger.connection()/Ledger.transaction() and state that self.local.db is per-thread and valid only between connection() and close().
Impact: low · Effort: s · Confidence: high
Check/sensor: grep -n '_connection' src/diwan/__init__.py returns only the comment; a doc-style check can assert every `see <name>` reference resolves to a defined symbol.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The comment on self.local says '(see _connection/transaction)', but the class defines connection and transaction; _connection does not exist in the file. A maintainer following the pointer to understand the thread-local lifecycle hits a dead reference, which is exactly the non-obvious part of the class (self.local.db exists only between first connection and close).
Finding key: ledger-stale-connection-comment
