---
schema: 1
id: sofa-riyfvxvfcxb5gjkw
title: Add a kill-and-resume test fixture for a long step
type: chore
created: '2026-12-13T09:49:53Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-vgxp6su5nflmpmcd
attachments: []
---

# Add a kill-and-resume test fixture for a long step

The resumability work (sofa-jepavbh3xeq) needs a test that kills a step mid-loop and asserts it resumes from
saved state.

Retro evidence: "A test fixture that kills a step mid-loop and asserts resume from saved state."

Fix: a fixture that starts a long step (multi-perspective review), kills it between sub-parts, relaunches, and
asserts the step resumes at the first unfinished sub-part and posts exactly one result. Blocked on / pairs with
the resumability feature.
