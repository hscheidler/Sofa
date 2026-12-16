---
schema: 1
id: sofa-4faf6d4e221896b80fbbaf8e4c14fb45
title: 'Acceptance: C3-spec-workflow-resolves'
type: chore
created: '2026-12-15T20:16:10Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-4faf6d4e221896b80fbbaf8e4c14fb45
links: []
attachments: []
---

{"artifact":"tests/sofa/test_spec_workflow.py","check":"PYTHONPATH=src USER=test python -m unittest tests.sofa.test_spec_workflow -k workflow_resolves","expected":"resolve_workflow(config/workflows/spec-driven.json) gives profile 'spec', processes include enhancement, internal-defect, imported-refactoring; imported-ktlo graph equals sofa's","id":"C3-spec-workflow-resolves","kind":"executable"}
