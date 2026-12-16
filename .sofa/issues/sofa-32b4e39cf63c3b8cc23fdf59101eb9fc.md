---
schema: 1
id: sofa-32b4e39cf63c3b8cc23fdf59101eb9fc
title: 'Acceptance: C4-init-binds-spec'
type: chore
created: '2026-12-15T20:16:10Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-32b4e39cf63c3b8cc23fdf59101eb9fc
links: []
attachments: []
---

{"artifact":"tests/sofa/test_spec_workflow.py","check":"PYTHONPATH=src USER=test python -m unittest tests.sofa.test_spec_workflow -k init_binds_spec (mocked prompts, pattern tests/sofa/test_profile.py:136-170)","expected":"initialize_config(repo,'spec') writes cfg['workflow']=='spec-driven.json', template['profile']=='spec', .sofa/spec-driven.json exists. Before: ValueError 'workflow must be sofa, chufu or none' (src/sofa/project_config.py:457-459)","id":"C4-init-binds-spec","kind":"executable"}
