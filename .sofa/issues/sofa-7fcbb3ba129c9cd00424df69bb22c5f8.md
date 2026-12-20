---
schema: 1
id: sofa-7fcbb3ba129c9cd00424df69bb22c5f8
title: Base-scope the review and audit probe result
type: task
created: '2026-12-13T18:40:19Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7fcbb3ba129c9cd00424df69bb22c5f8
links:
- type: parent-child
  target: sofa-3lugueggkehl3rh6
- type: blocks
  target: sofa-9c69aecfd5388a548a1c28382fe29ef4
attachments: []
---

Split decide route half into Promoter.route(in_scope, verdicts); decide(reports,names) normalizes then calls route, same four outcomes (src/sofa/promote.py:296-336). Add Promoter.scope_by_base(findings, base): out_of_scope finding whose probe is absent moves to in_scope, attribution forced 'introduced', reclassified_from recorded, status re-derived open; present and unprobed stay out_of_scope. Call probe once per out_of_scope finding in review before file_followup (src/sofa/promote.py:128-133). Store base beside head in impl['adversarial_review'] (src/sofa/promote.py:134-135); log implement.review_base_probe {signature,location,path,symbol,result,base}; review_report names base sha and each probe result (src/sofa/promote.py:191-222). Add ScopeByBaseTests and BaseProbeTests integration cases.
