---
schema: 1
id: sofa-54lguil6sz54jkaz
title: 'Coordinator step-failure policy: backoff, better-model or higher-budget rerun,
  human review'
type: chore
created: '2026-12-12T14:47:23Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-6yyypad7vtsf2cq4
attachments: []
---

Requirements 456, 458 and 465 define how the Coordinator responds to a failed step, and none of it is implemented today. A failed step must be retried with increasing delays up to a maximum number of attempts, and work beyond the maximum goes to a failed-work queue for review (458). The Coordinator must choose the response from the cause: rerun with a better model when the agent made no progress toward the goal, rerun with a higher budget when the agent was almost done, or trigger a human review when the agent did something else (456). A restarted step counts its previous run as waste only when the rerun does not pick up where the interruption left off (457), and the last progress, limiting resource and reason for a pause must be visible (465).

Today the controller counts one flat attempt on every failed step and holds the item at the cap regardless of cause. This is observable overnight: a verifier that exceeded the model timeout consumed attempts and reached the cap like a genuine defect, and a task that had made most of its progress was parked the same way as one that had made none. Add a failure policy that classifies each failed step from its transcript (transient infrastructure, no-progress, near-done, wrong-direction), applies bounded increasing-delay backoff for transient faults, reruns with the next or a stronger model when there was no progress, reruns with a higher budget when progress was close, and otherwise raises a human review; record per run whether it made progress so waste is accounted correctly. The delivery and planning step loops must both use it.
