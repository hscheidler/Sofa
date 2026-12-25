---
schema: 1
id: sofa-ulaet3oozyswwvai
title: Deduplicate the near-identical pause-clearing and model-event abstractions
type: chore
created: '2026-12-24T06:07:41Z'
author: sofa
source: null
external_ref: sofa:quality-review:ba3ed27cfb1ac17e44d996c0413db750
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause / Ledger.clear_reconciled_pause / Ledger.retire_local_attempt / Ledger.exhaust_model / Ledger.hold_model
Observed: Three encodings of 'a pause is reconciled once nothing is pending' and two copies of 'latest unexpired model event', plus two public names for one reservation reader.
Expected: One `_clear_reconciled_pause(require_idle: bool, period=None, reason=...)` implementation used by all three sites; one model-event helper parameterised by event kind; retire `unsettled_reservations` (or keep it as a deprecated alias with a single call site).
Evidence: Smells recorded: 'duplicated code' — clear_unreconciled_pause and clear_reconciled_pause both query `paused == 'unreconciled provider request'`, return False when any request is pending, update `pool SET paused=NULL,reset_at=NULL` and write a `resume` event, differing only by an active-run check ('Unlike the boot variant, this does not require the pool to be idle' — a parameter, not a separate abstraction); 'duplicate abstraction' — retire_local_attempt re-encodes the rule inline: `UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL AND period=(SELECT period FROM runs WHERE id=?) AND NOT EXISTS(SELECT 1 FROM requests q JOIN runs r ON r.id=q.run WHERE q.state='pending' AND r.report IS NOT NULL)`; 'duplicate abstraction' — exhaust_model/exhausted_until and hold_model/held_models write/read single encoded events with the identical predicate `at >= datetime(?, 'unixepoch', '-2 days') ORDER BY rowid DESC`, differing only in event kind and reset/until naming; also 'Middle Man' — `unsettled_reservations` is `return self.reserved_with_pending()` (two public names, one query, docstring admits it).
Suggested change: Collapse the two clear_*_pause methods plus the inline retire_local_attempt UPDATE into one parameterised helper; extract `_latest_model_event(kind, model)` shared by exhausted_until and held_models; delete unsettled_reservations and update its one reader.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Grep/ast check that the unpause UPDATE and the `-2 days` model-event predicate each appear once; run tests/sofa/test_ledger_wedge_sweep.py and tests/diwan/test_ledger_set_budget.py to confirm pause/recovery behaviour is unchanged after consolidation.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py, tests/diwan/test_ledger_set_budget.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Pause-clearing policy exists in three places (clear_unreconciled_pause, clear_reconciled_pause, and an inline UPDATE inside retire_local_attempt) and the model-exhaustion/hold record pair is two copies of the same 'latest unexpired model event' query. Both encode one rule several ways, so a fix or window change must be repeated and can diverge.
Finding key: ledger-duplicate-pause-and-model-events
