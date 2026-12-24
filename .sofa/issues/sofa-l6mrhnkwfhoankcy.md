---
schema: 1
id: sofa-l6mrhnkwfhoankcy
title: 'Process review: repeated referee loop for sofa-c0e294d738e68aef636f3bc4250ce962'
type: task
created: '2026-12-24T03:50:02Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-ar6wnms5pqeybvmh
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-c0e294d738e68aef636f3bc4250ce962 — Add timeout=60 and try/except to the gateway probe
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 2 reached: check-build failed: types: src/sofa/dashboard_m3.py:524: error: item "none" of "any | list[any] | none" has no attribute "__iter__" (not iterable) [union-attr] | src/sofa/dashboard.py:3025: error: incompatible types in assignment (expression has type "tuple[()]", variable has type "valuesview[parameter]") [assignment] | src/sofa/dashboard.py:3028: error: too many arguments [call-arg]
Last failure: Correction limit 2 reached: check-build failed: types: src/sofa/dashboard_m3.py:524: error: Item "None" of "Any | list[Any] | None" has no attribute "__iter__" (not iterable)  [union-attr] | src/sofa/dashboard.py:3025: error: Incompatible types in assignment (expression has type "tuple[()]", variable has type "ValuesView[Parameter]")  [assignment] | src/sofa/dashboard.py:3028: error: Too many arguments  [call-arg]

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
