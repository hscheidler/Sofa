---
schema: 1
key: component-controller
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- schema-diwan
- labels-and-cursors
- budget-model
supersedes: []
---

src/sofa/controller.py - the scheduler for one project.

Claims a step's issue as a lease (Tracker.claim; a reaper releases expired leases, but reclaim is normally
event-driven: launch releases every orphaned claim and a killed step releases its own). Picks the first
eligible step in ordered_steps() order, checks per-model availability (a model deferred on a 429 or a killed
slot is skipped, not re-claimed), supervises the worker process, and recovers interrupted attempts. Health
and status come from diagnostics(); launch/stop are lifecycle().
