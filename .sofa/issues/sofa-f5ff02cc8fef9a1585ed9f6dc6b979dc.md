---
schema: 1
id: sofa-f5ff02cc8fef9a1585ed9f6dc6b979dc
title: 'Acceptance: c3-projection-dedup'
type: chore
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-f5ff02cc8fef9a1585ed9f6dc6b979dc
links: []
attachments: []
---

{"artifact":"projection in src/sofa/planning.py + Store double","check":"Red test: project same finding twice through scan-retrospectives projection; assert one store issue created, second pass bumps sofa:repeat-count/seen_count, items in internal-enhancements stay 1.","expected":"One item per distinct finding; repeat bumps seen_count; no duplicate issue ids","id":"c3-projection-dedup","kind":"executable"}
