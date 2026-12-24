---
schema: 1
id: sofa-2lxlu6ion23ldp4d
title: Deduplicate pause-clearing logic
type: chore
created: '2026-12-24T06:12:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:f22ac44ee7030d699ff4fa2544d4a15d
links:
- type: duplicates
  target: sofa-6lqlbv23pr6fhqsh
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause / Ledger.clear_reconciled_pause / Ledger.retire_local_attempt
Observed: Three copies of the pause-reconciliation rule with subtly different conditions and no shared constant for the pause token.
Expected: One pause-clearing routine with an explicit require_idle/period parameter and one named pause-state constant.
Evidence: Both clear_* methods query `paused == 'unreconciled provider request'`, return False when any request is pending, update `pool SET paused=NULL,reset_at=NULL`, and write a `resume` event; the boot variant adds an active-run check. retire_local_attempt repeats the predicate inline: `UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL AND period=(SELECT period FROM runs WHERE id=?) AND NOT EXISTS(SELECT 1 FROM requests q JOIN runs r ON r.id=q.run WHERE q.state='pending' AND r.report IS NOT NULL)`.
Suggested change: Add PAUSE_UNRECONCILED constant and a single _clear_reconciled_pause(db, period, require_idle) helper; have both public methods and retire_local_attempt call it.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Refactor tests asserting each current caller behavior (operator clear, boot clear, retirement clear) against the single routine, plus a source check that 'unreconciled provider request' appears once.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

clear_unreconciled_pause, clear_reconciled_pause and an inline SQL predicate in retire_local_attempt all implement the same 'pause is reconciled once nothing is pending' rule. The docstrings themselves describe the difference as whether the pool must be idle. Collapse into one parameterized method so the policy has one owner.
Finding key: ledger-pause-clearing-dup
