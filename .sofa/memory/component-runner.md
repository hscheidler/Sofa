---
schema: 1
key: component-runner
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- schema-diwan
- component-planner
supersedes: []
---

src/sofa/runner.py - the one-step coordinator.

freeze()/bundle_for_step() build a step's prompt, routes, token/iteration limits and USD reserve
(reserve_classes sizes the reserve so a metered route's worst case fits). dispatch() admits a candidate to
the ledger (diwan.admit), runs the model through the metered bridge, validates the final JSON
(result(), validate_report) and publishes the projection (planning.project / store.project_step).
answer_schema() constrains the final answer for the JSON-grammar local model.
