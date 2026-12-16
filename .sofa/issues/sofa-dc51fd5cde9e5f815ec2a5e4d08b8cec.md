---
schema: 1
id: sofa-dc51fd5cde9e5f815ec2a5e4d08b8cec
title: 'Acceptance: C7-revise-cap-parks'
type: chore
created: '2026-12-15T20:16:10Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-dc51fd5cde9e5f815ec2a5e4d08b8cec
links: []
attachments: []
---

{"artifact":"tests/sofa/test_spec_workflow.py","check":"PYTHONPATH=src USER=test python -m unittest tests.sofa.test_spec_workflow -k revise_cap_parks","expected":"after operator.design_revision_limit revisits item parks to failed-work with reason; no further gate","id":"C7-revise-cap-parks","kind":"executable"}
