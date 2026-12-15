---
schema: 1
id: sofa-58be2180ee6bb9e59a20acdb9030cb8d
title: 'Acceptance: C7'
type: chore
created: '2026-12-14T19:31:47Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-58be2180ee6bb9e59a20acdb9030cb8d
links: []
attachments: []
---

{"artifact":"tests/sofa/test_model_pools.py, config/models/models.yaml","check":"Diff property test: edit only `config/models/models.yaml` pool membership (add a model from the other provider to `classification`), run `test_model_pools` + `test_planner` + `test_preflight`","expected":"Both pass with no edit to `project_config.py`, `report.py`, `gateway_admin.py` \u2014 membership edit, no guard edit. This is the item's A4 acceptance and the check that fails today.","id":"C7","kind":"executable"}
