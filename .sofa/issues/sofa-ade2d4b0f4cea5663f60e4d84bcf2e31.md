---
schema: 1
id: sofa-ade2d4b0f4cea5663f60e4d84bcf2e31
title: 'Acceptance: guard-approved-replay'
type: chore
created: '2026-12-16T18:39:20Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ade2d4b0f4cea5663f60e4d84bcf2e31
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decision_unwind_in_writer.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_decision_unwind_in_writer.DecisionReplayRepairTest.test_approved_replay_closes_gate_and_drops_waiting_label -v","expected":"exit 0; tick() returns [{'state': 'approved'}]; store.issue(gate)['status'] == 'closed'; 'sofa:waiting' not in waiter labels","id":"guard-approved-replay","kind":"executable"}
