---
schema: 1
id: sofa-z2yptk6qzfs5q7nx
title: 'Process review: repeated referee loop for sofa-66b7214f874ec5881e74fb02ee37420e'
type: task
created: '2026-12-24T03:37:28Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-ar6wnms5pqeybvmh
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-66b7214f874ec5881e74fb02ee37420e — Widen guards-mode to declared guard paths
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 3 reached: check-build failed: types: src/sofa/dashboard_m3.py:524: error: item "none" of "any | list[any] | none" has no attribute "__iter__" (not iterable) [union-attr] | src/sofa/dashboard.py:3025: error: incompatible types in assignment (expression has type "tuple[()]", variable has type "valuesview[parameter]") [assignment] | src/sofa/dashboard.py:3028: error: too many arguments [call-arg]
Last failure: Correction limit 3 reached: check-build failed: types: src/sofa/dashboard_m3.py:524: error: Item "None" of "Any | list[Any] | None" has no attribute "__iter__" (not iterable)  [union-attr] | src/sofa/dashboard.py:3025: error: Incompatible types in assignment (expression has type "tuple[()]", variable has type "ValuesView[Parameter]")  [assignment] | src/sofa/dashboard.py:3028: error: Too many arguments  [call-arg]

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
