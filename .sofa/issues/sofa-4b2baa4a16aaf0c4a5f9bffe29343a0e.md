---
schema: 1
id: sofa-4b2baa4a16aaf0c4a5f9bffe29343a0e
title: Log fallback chain and exhaustion reason per step
type: task
created: '2026-12-13T05:39:11Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4b2baa4a16aaf0c4a5f9bffe29343a0e
links:
- type: discovered-from
  target: sofa-o4xkfuwwyu2tzogf
- type: grouped-into
  target: sofa-498c21dbfacf40973ffa1bd83b5f5653
attachments: []
---

Mechanism: structured activity logging. Location src/sofa/controller.py:648-672 refusal/deferral path. Emit event each provider refusal. Fields: step, issue, model, provider status, reject reason, eligible alternates left. On final deferral emit event naming inventory exhaustion and models tried. Batches gap 2. Cost: one activity call per refusal. No extra gateway call. No b-tree hot-path work.
