---
schema: 1
id: sofa-2o5jswaavfo35xoa
title: Implement the self-improvement scan for inefficiencies (requirements 2a)
type: chore
created: '2026-12-12T17:47:39Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-a3qu243rrvxkzacv
- type: blocks
  target: sofa-ngg7pgy3c4wipkvn
attachments: []
---

Requirements section 2a, "Scan for Inefficiencies", is not implemented. It defines a scheduled producer that keeps Sofa improving itself: a sensor step that scans stored retrospectives and identifies opportunities to reduce cost or work; a sensor step that scans stored tasks and writes an observer retrospective so the difference between the agent's own retrospective and the observer's is an improvement signal (and can change which models are usable for a step); steps that generate issues to improve tooling, skills and model routing; a sensor that compares actual cost against the estimate and improves the estimation process; a step that creates experiments for model or skill changes; and an output queue of internal-enhancements where the changes are reviewed against project goals and can get a human review.

Today nothing scans retrospectives or self-generates these issues; improvements are found only by accident during another step (for example a review filing a follow-up defect tonight). Add the producer process and its process graph: it reads the durable step traces and retrospectives (which are already recorded per step), emits issues into the internal-enhancements queue, and honours its own budget, since Sofa is its own customer and needs one. Keep it safe to repeat, since a scan can be triggered more than once.
