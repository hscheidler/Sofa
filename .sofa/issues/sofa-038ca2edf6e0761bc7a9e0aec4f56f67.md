---
schema: 1
id: sofa-038ca2edf6e0761bc7a9e0aec4f56f67
title: Record compaction and keep waste accounting a resume
type: task
created: '2026-12-12T16:32:08Z'
author: sofa
source: null
external_ref: sofa:task:sofa-038ca2edf6e0761bc7a9e0aec4f56f67
links:
- type: parent-child
  target: sofa-pg75axy7v37mht2v
- type: validates
  target: sofa-e3e1d33cd568a55852cca0677986dd46
- type: blocks
  target: sofa-aaf09c53d27843ccbbe9c016f920d6c3
attachments: []
---

After a successful compaction, call record("context.compacted", run, before, after, dropped) in src/sofa/gateway.py using the same record callback as tool.result (redaction in src/sofa/activity.py:101-123). Run stays one ledger run: every request still begin_request/settle, run completes normally. Verify src/sofa/experiment_report.py:126-128 does not list the compacted run as repeated waste (keys on state=failed + repeat_key). Extend tests/sofa/test_gateway_context.py with the record callback and ledger state assertions.
