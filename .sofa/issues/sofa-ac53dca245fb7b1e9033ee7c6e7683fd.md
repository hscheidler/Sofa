---
schema: 1
id: sofa-ac53dca245fb7b1e9033ee7c6e7683fd
title: Pin write_json and write_jsonl to one durable-write contract
type: task
created: '2026-12-15T19:05:48Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ac53dca245fb7b1e9033ee7c6e7683fd
links:
- type: discovered-from
  target: sofa-gmn5kfsdmc4tf6be
- type: validates
  target: sofa-550bdb2a9ab9a73bb229cc8b028945cc
- type: validates
  target: sofa-9d01ff92e4a9e6b9c2f2bcff75e45ba8
attachments: []
---

write_json (src/sofa/project_config.py:149-160) and write_jsonl (:163-179) are two copies of an atomic write with no shared durable-write helper and no contract test tying them to the pattern ottoman pins (src/ottoman/store.py:77-99, tests/ottoman/test_atomic_write_fsync.py). Extract one helper in project_config that flushes and fsyncs the temp file before replace and fsyncs the directory after, route both writers through it, and add tests/sofa/test_project_config_durable_contract.py spying os.fsync/os.replace/os.open to assert that order for both writers. Keep write_json's signature and its symlink refusal unchanged. Cost: one extra fsync per write plus one directory open/fsync per write; config writes are rare and never on a hot path.
