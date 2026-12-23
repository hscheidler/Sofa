---
schema: 1
id: sofa-7d02c3a9fc5b540b8fdac87fa619e3d9
title: Pin select_model refusal for unapproved classifier slot
type: task
created: '2026-12-17T06:17:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7d02c3a9fc5b540b8fdac87fa619e3d9
links:
- type: parent-child
  target: sofa-bg6lzt77tfongyvc
attachments: []
---

Test-only regression pin; no production edit. Add class SelectModelRefusalTests to tests/sofa/test_planner.py beside ClassifierOpTests (tests/sofa/test_planner.py:16). Call sofa.project_planner.select_model directly, since existing suite patches it away (tests/sofa/test_planner.py:58). Import Refused from diwan in the test module. Three cases: (a) op['classifier_deployments']={'a/x': {...}} with slot 'z-ai/unapproved' raises Refused with message 'classifier not in approved pool' (src/sofa/project_planner.py:211-212); (b) op without 'classifier_deployments' key raises same Refused; (c) op['classifier_deployments']={'z-ai/approved': 'dep-1'} with op['classifier_gateway']='https://gw' returns base==gateway, model=='z-ai/approved', deployment=='dep-1' (src/sofa/project_planner.py:213-214). Happy-path case reaches classifier_headers(private) (src/sofa/project_planner.py:214): patch it to a fixed dict if it reads state files, or pass a temp private dir. Use assertRaisesRegex or assertRaises plus message assertion so message text is pinned. Afterwards: select_model signature, messages and behaviour unchanged; health (src/sofa/project_planner.py:235) and plan (src/sofa/project_planner.py:491) untouched; HealthLabelTests passing unchanged. Falsifier for C2/C3: delete or weaken the guard at src/sofa/project_planner.py:211-212 and the new cases fail. Falsifier for C4: rebase line dropping classifier_gateway fails the base assertion.
