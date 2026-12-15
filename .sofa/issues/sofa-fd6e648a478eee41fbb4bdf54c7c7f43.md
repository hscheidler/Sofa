---
schema: 1
id: sofa-fd6e648a478eee41fbb4bdf54c7c7f43
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T19:20:15Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fd6e648a478eee41fbb4bdf54c7c7f43
links: []
attachments: []
---

{"artifact":"tests/sofa/test_project_config_write_json_fsync.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_project_config_write_json_fsync.WriteJsonDurabilityGuard.test_write_json_fsyncs_temp_file_before_replace","expected":"Exit 0. Spied events contain a 'fsync' before the single 'replace'; target holds the payload. Recorded red at base 6d0c9ea: 'fsync' not found in ['replace'], 1/1127 failed.","id":"c1","kind":"executable"}
