---
schema: 1
id: sofa-3427bea2f25cd50faa65e6fcda922a9c
title: sofa init binds spec profile; display names for both workflows
type: task
created: '2026-12-15T20:16:10Z'
author: sofa
source: null
external_ref: sofa:task:sofa-3427bea2f25cd50faa65e6fcda922a9c
links:
- type: parent-child
  target: sofa-qjdpdqyepkaw52f3
- type: validates
  target: sofa-32b4e39cf63c3b8cc23fdf59101eb9fc
- type: validates
  target: sofa-322efe41778695a770b6b570f1697c1d
- type: blocks
  target: sofa-e6cc20a85c55614802784bb9417fbceb
- type: blocks
  target: sofa-mysj2ypan2hf54no
attachments: []
---

Bind spec workflow in init. src/sofa/project_config.py:28 add WORKFLOW_CHOICES["spec"] = (SPEC, "spec") with SPEC = "shared:spec-driven.json". Update prompt text and ValueError message at :452-459 to list sofa, spec, chufu, none; keep existing keys. Display names: key sofa -> "Lights-out Software Factory", key spec -> "Specification driven development" in prompt text and docs. Update docs/design/requirements.md:3 and README.md workflow section; no key rename. Extend tests/sofa/test_spec_workflow.py with init_binds_spec test mocking prompts like tests/sofa/test_profile.py:136-170.
