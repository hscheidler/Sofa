---
schema: 1
id: sofa-edf7zkyz3e3l2dsz
title: A parked or held prerequisite silently starves every task that blocks on it
type: chore
created: '2026-12-14T19:16:02Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# A parked or held prerequisite silently starves every task that blocks on it

## Observed

`storage._ready` offers an item only when every `blocks` prerequisite is closed, so a prerequisite that is
parked (`sofa:q-failed-work`) or held (`sofa:needs-inspection`) never closes and every dependent waits forever.

On the live store, **30 of the 97 `sofa:q-ready-for-implementation` items are blocked by a parked or held
prerequisite** (e.g. `sofa-109855f9`, `sofa-85a08c04` wait on the held `sofa-876882f2`; `sofa-3b8159ee` waits on
the parked `sofa-d5bda8ca`; `sofa-c5993fcd`, `sofa-6471fdbd`, `sofa-76104dd1` wait on the parked `sofa-ae440a00`).
Only 14 of the 97 are actually claimable. So the "97 ready" the report shows is 14 dispatchable tasks plus 80
waiting on prerequisites - and 30 of those 80 wait on a prerequisite that has already stopped.

## Expected

A parked/held prerequisite must be visible as the cause, not just "blocked": the dependent is not waiting on
work that will happen. At minimum the report/`status` should name, per blocked dependent, that its prerequisite
is failed-work/held (the same "name the blocker" rule the ready-queue refill already states), and the operator
should see the cascade size. Better: the park of a prerequisite is itself a signal that its dependents are now
stuck.

## Acceptance

`status`/report exposes blocked items whose prerequisite is parked or held (count and ids), so a set of parked
prerequisites reads as "N downstream tasks waiting on failed work" rather than as a large ready queue. Test: a
fixture with a parked prerequisite and a dependent reports the dependent as blocked-by-parked.
