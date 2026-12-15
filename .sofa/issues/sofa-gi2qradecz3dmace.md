---
schema: 1
id: sofa-gi2qradecz3dmace
title: Ledger wedges when a delivery step dies between begin_request and settle
type: chore
created: '2026-12-13T08:24:51Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-a6op3rhrvr2fi2nu
attachments: []
---

# Ledger wedges when a delivery step dies between begin_request and settle

A single delivery step that dies after `begin_request` but before `settle` leaves its run `state='reserved'`
with a `pending` request, and the whole factory stops dispatching until a person intervenes.

Observed 2026-12-13:
- `validate-and-merge.adversarial-review` for sofa-193cbe48382 started 08:16:06.
- 08:17:47 controller logged `ledger.blocked unreconciled provider request`.
- The step's worker process was gone (no process in the container), but run `6c28c79bea` stayed `reserved`
  with one `pending` request for 10+ minutes; no `ledger.recovered` event.
- `clear_reconciled_pause` refuses (requires no pending request) and `clear_unreconciled_pause` refuses
  (requires no pending request AND no active run) — so a relaunch alone does not clear it either.
- Only an operator `ledger.retire_local_attempt(run, ...)` unwedged it; the factory resumed immediately.

Why it happens:
- `controller.finish` retires the ledger run (`recover_planning_attempt` → `retire_local_attempt`) only for
  *planner* steps (`"queue" in self.steps[name]`); for a non-planner step it calls `failed_issue`, which
  releases the claim and records the retry but does **not** touch the ledger run.
- The worker loop also deletes a worker on a `finish()` exception without retiring its run.
So a delivery step that the controller kills (deadline/forced) — or whose `finish` raises — can leave its
reservation outstanding, and nothing reconciles it.

Expected:
- An unreconciled-request pause whose run has no live worker should be reconciled automatically: the worker
  is gone, so the request is at worst unknown spend, and the run can be retired (this is exactly what
  `retire_local_attempt` already does, and what `clear_unreconciled_pause` does for a run that is not
  reserved).
- The controller should guarantee that every reserved run it no longer supervises a worker for is retired
  (a sweep in `advance`/`ledger_gate`, or retry in `finish` for every step, not only planner steps), so no
  single killed delivery step can halt the factory.

Acceptance: kill a delivery step between `begin_request` and `settle` (or force a shutdown at that moment);
with the worker gone, the pause clears on its own within a bounded time and the item is retried, with no
operator action.
