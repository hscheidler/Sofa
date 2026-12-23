---
schema: 1
id: sofa-odrflvzxpu6y3ddk
title: Split Delivery's unrelated facets (capacity, metered turns, human gate, acceptance)
  into named collaborators
type: chore
created: '2026-12-21T06:51:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:a2e7f33f187d402e5d3454e9d0957d24
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery
Observed: One object mixes admission, accounting, workflow branching and merge acceptance, so no single reading path through the class explains one responsibility.
Expected: Delivery keeps a narrow orchestration surface; ledger-facing metered turns, acceptance/merge, correction policy and the human gate live in separate units with their own entry points.
Evidence: Delivery exposes capacity(), claim()/_claim(), model(), correct(), gate(), accept(), advance()/_advance(); static tracing shows capacity() probes host limits, model() pins/admits/resumes metered runs and bridges transport, correct() applies correction caps, gate() writes a decision, accept() validates and updates refs/ledger rows, _advance() branches over workflow steps. Same split is visible in __init__'s ten parameters (state, ledger, store, bundles, gateway, traces, transport, select_route, allow_crc_skip, approval_paths, approval_lines, output_cap).
Suggested change: Extract collaborators: a metered-turn/model-run unit (model + pin/digest + ledger admission), an acceptance unit (accept + ref update + receipt checks), a correction-policy unit (correct + caps), and keep Delivery delegating from claim/advance/gate.
Impact: high · Effort: xl · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_delivery tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery_records (existing seams already build Delivery via __new__ and stub ledger/store, which eases the split)
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The class is the entry point for host capacity probing, claim admission, model routing/transport, correction caps, human decisions, Git acceptance/merge and workflow branching. A reader opening Delivery to understand one behaviour meets seven methods with unrelated change reasons, and callers must know which facet they are using. Splitting the facets (while keeping Delivery as thin orchestration) would let each concern be read on its own.
Finding key: delivery-large-class
