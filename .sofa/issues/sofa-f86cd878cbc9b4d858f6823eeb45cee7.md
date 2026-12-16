---
schema: 1
id: sofa-f86cd878cbc9b4d858f6823eeb45cee7
title: 'Guard gateway_rows: non-list model_list fails with named catalog error'
type: task
created: '2026-12-15T13:51:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f86cd878cbc9b4d858f6823eeb45cee7
links:
- type: discovered-from
  target: sofa-zv5v5jjcaoxzdwhp
- type: validates
  target: sofa-559078d5db0e30c9ea6f0feb74a077d4
- type: validates
  target: sofa-a08fbfb653a3349220ada4da06d1c35f
attachments: []
---

>- Gap: gateway_rows return contract unguarded (src/sofa/project_config.py:66-69).
- Bad operator edit: 'model_list:' empty -> None; scalar -> 5.
- Callers loop it: project_config.py:75, :90, :103, :332, :349, :370 -> TypeError.
- Marginal harm: no degrade record, unclear error.
- Fix: isinstance(rows, list) guard inside gateway_rows.
- On bad rows raise ValueError naming SHARED/config/gateway/strata.yaml and key model_list.
- ValueError sits in route_parallel_caps caught tuple -> degrade to {} runs (source: defect record).
- Rejected: guard loop at src/sofa/project_config.py:87 only; five callers share the read.
- Rejected: logger field; project_config.py has no logging, message carries facts cheaper.
- Cost: one isinstance check per catalog read; five call sites, no hot path.
