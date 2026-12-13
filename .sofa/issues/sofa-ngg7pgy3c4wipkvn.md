---
schema: 1
id: sofa-ngg7pgy3c4wipkvn
title: 'Add process triggers: interval, calendar, condition, event and manual (requirements
  5)'
type: chore
created: '2026-12-12T19:17:20Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Requirement 448: "Processes can be triggered by a fixed interval, a calendar schedule, a condition check, an event, or manually. Because events can arrive more than once, triggered actions must be safe to repeat. We have both push and pull events, e.g. a pull event could be an empty implementation ready queue and trigger more external defect reviews, a push event could be too many rework tasks trigger a pause of all processes that create more implementation ready tasks." None of this exists. The controller runs its configured process graph continuously; there is no way to run a process on a schedule, on a condition, or on an event, and no manual trigger, so a producer such as the 2a self-improvement scan cannot be scheduled and a queue-driven pull like "empty ready queue -> more intake" cannot fire. This is visible tonight: the factory goes idle the moment every queue is drained or blocked, and nothing pulls new work.

Implement process triggers on the controller: a trigger is a fixed interval, a calendar schedule, a condition check over the store/queues, an event (push) or a manual invocation. A trigger enqueueing work must be safe to repeat, since events can arrive more than once. Support at least the two documented cases: a pull trigger that fires when the implementation ready queue is empty and pulls more external defect/enhancement intake, and a push trigger that pauses the processes that create ready work when the count of rework tasks crosses a threshold. Manual invocation should run the same trigger path an operator can fire by hand.
