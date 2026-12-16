---
schema: 1
id: sofa-8c49ffacfb1d12f6deb84f2d74ecfc45
title: Guard both _ledger reads and repair the sensor fixture
type: task
created: '2026-12-15T03:20:11Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8c49ffacfb1d12f6deb84f2d74ecfc45
links:
- type: parent-child
  target: sofa-zgtxf6ehhft772zt
- type: validates
  target: sofa-1340af9fa160900ca32bff69cfcfa730
- type: validates
  target: sofa-31d56d8fea2b50a54196b3c04d7be5dd
attachments: []
---

Edit src/sofa/report.py:130-141. Add private helper reading table columns (PRAGMA table_info or sqlite_master). Read runs only when table runs has column state; else runs={}. Read cost only when requests has route,input,output,cost; else cost=[]. No OperationalError catch. Repair sensor fixture tests/sofa/test_report_missing_requests_table.py to build runs(id,item,step,state,timestamp,error,error_class) with one committed row so the requests read is the failing line. Must hold: runs-only ledger returns runs figures, cost [], requests 0, spent_pico_usd 0, no raise; sensor red reason matches reported symptom; well-formed ledger output unchanged; recent_runs and _read_only untouched.
