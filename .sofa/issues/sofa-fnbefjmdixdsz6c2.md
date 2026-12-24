---
schema: 1
id: sofa-fnbefjmdixdsz6c2
title: Run/request state vocabulary is re-encoded as SQL literals across many methods
type: chore
created: '2026-12-24T06:32:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:8592648d9ceb954e5282ee7055fdcbbf
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger state literals
Observed: Every state transition repeats raw state strings inline, including the pause token `'unreconciled provider request'` in cancel and both pause clearers.
Expected: Named constants (or a small state module) define terminal and live states once, and queries build their predicates from them.
Evidence: The run/request state machine is re-encoded as SQL string literals in each method rather than in one transition table: `state NOT IN ('done','failed','cancelled')` appears in CONCURRENCY_INDEXES (two statements), Ledger.admit, Ledger.resume, Ledger.clear_unreconciled_pause; `state='reserved'` guards appear in Ledger.cancel, Ledger.begin_request, Ledger.defer_local_attempt, Ledger.retire_local_attempt, Ledger.complete; `state='publishing'` in Ledger.complete, Ledger.published, Ledger.abandon.
Suggested change: Define module constants for run/request states and the pause token, and build the SQL predicates (e.g. a shared TERMINAL_STATES fragment) from them.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: grep -n "state NOT IN\|state='reserved'\|state='publishing'\|unreconciled provider request" src/diwan/__init__.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

State literals like `'done','failed','cancelled'`, `'reserved'`, `'publishing'` and `'unreconciled provider request'` appear in SQL strings throughout the class (CONCURRENCY_INDEXES, admit, resume, cancel, begin_request, complete, published, abandon, clear_*_pause). Adding or renaming a state requires lockstep edits at every dispatch point, and a reader cannot discover the state machine in one place. Introduce named state constants and a single transition/terminal-state definition reused in the queries.
Finding key: ledger-state-literals-scattered
