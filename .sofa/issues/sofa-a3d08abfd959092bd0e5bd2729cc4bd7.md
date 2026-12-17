---
schema: 1
id: sofa-a3d08abfd959092bd0e5bd2729cc4bd7
title: fsync temp file before replace in project_config write_json and write_jsonl
type: task
created: '2026-12-15T19:20:16Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a3d08abfd959092bd0e5bd2729cc4bd7
links:
- type: parent-child
  target: sofa-gmn5kfsdmc4tf6be
- type: validates
  target: sofa-fd6e648a478eee41fbb4bdf54c7c7f43
- type: validates
  target: sofa-fe185a682239dfa2d27e59f4b01548f2
- type: validates
  target: sofa-8f6d7fb7d5d675be114db22f0243e4f0
- type: validates
  target: sofa-96c4cbe17393884d086129d2d1a09e56
- type: validates
  target: sofa-3ec57cb5aa9b790659d7bceaf2c75d38
- type: validates
  target: sofa-f35e341a63a663129b5f927972bdf654
attachments: []
---

In src/sofa/project_config.py write_json (:149-160): after json.dump and the trailing newline write, call f.flush() then os.fsync(f.fileno()) before f.close() and tmp.replace(path). os already imported (project_config.py:10). Do not fsync after close: f.close() invalidates the descriptor. Mirror same flush+fsync-before-replace in write_jsonl (:163-179), same file, same gap. Keep signatures write_json(path, value) / write_jsonl(path, records), symlink refusal first, indent rule, trailing newline, finally tmp.unlink. No directory fsync: sofa has no _fsync_dir; defer as separate item. No caller edits at project_config.py:518,637,639, triggers.py:382, project_planner.py:394,407, controller.py:1465. Keep tests/sofa/test_project_config_write_json_fsync.py unchanged (protected sensor).
